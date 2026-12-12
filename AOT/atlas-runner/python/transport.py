import copy
import json
import math

ALIASES = dict(action_items='action_items', action_summary='action_summary', streaming_summary='review_streaming_summary', temporal_date_quality='review_temporal_date_quality', db_budget_actions='db_budget_actions', db_query_log='db_query_log', catalog='catalog_rows', resource_reconciliation='resource_reconciliation_rows', canonical_resource_reconciliation='canonical_resource_reconciliation_rows', current_run_source_map_audit='current_run_source_map_audit_rows', source_map_crosswalk='source_map_crosswalk_rows', source_resolution_delta='source_resolution_delta_rows', legacy_resource_audit='legacy_cartography_audit_rows', columns='column_profile_rows', column_summary='column_profile_summary', panels='panel_groups', qa='qa_items', run_summary='run_summary')

HARD_MAX_BYTES = 67108864

WORK_LIMITS = dict(tables=4096, path_depth=16, schemas_per_table=64,
                   keys_per_schema=64, key_utf8_bytes=128, rows=100000,
                   cells=1000000, json_depth=128)

UNSAFE_KEYS = {'__proto__', 'constructor', 'prototype'}

def compact(value):
    return json.dumps(value, ensure_ascii=False, separators=(',', ':'), allow_nan=False)

def _finite_number(value):
    if type(value) not in (int, float):
        return False
    try:
        return math.isfinite(float(value))
    except OverflowError:
        return False

def _integral(value):
    return _finite_number(value) and value == int(value)

def _byte_limit(max_bytes=None):
    if max_bytes is None:
        return HARD_MAX_BYTES
    if not _integral(max_bytes) or max_bytes <= 0:
        raise ValueError('Invalid transport byte limit')
    return min(HARD_MAX_BYTES, int(max_bytes))

class _Budget:
    def __init__(self, maximum):
        self.maximum = maximum
        self.total = 0

    def add(self, charge):
        self.total += charge
        if self.maximum is not None and self.total > self.maximum:
            raise ValueError('Transport byte budget exceeded')

def _charge_string(value, budget):
    budget.add(2)
    for char in value:
        code = ord(char)
        if 0xd800 <= code <= 0xdfff:
            raise ValueError('Invalid Unicode scalar string')
        if char in '"\\\b\t\n\f\r':
            budget.add(2)
        elif code < 32:
            budget.add(6)
        else:
            budget.add(1 if code < 128 else 2 if code < 2048 else 3 if code < 65536 else 4)

def _charge_graph(value, budget, depth=0, active=None, reject_proto=False):
    """Walk every serialized occurrence without materializing JSON or a clone."""
    if depth > WORK_LIMITS['json_depth']:
        raise ValueError('Transport JSON depth exceeded')
    kind = type(value)
    if value is None:
        budget.add(4)
    elif kind is bool:
        budget.add(4 if value else 5)
    elif kind in (int, float):
        if not _finite_number(value):
            raise ValueError('Invalid finite JavaScript number')
        budget.add(32)
    elif kind is str:
        _charge_string(value, budget)
    elif kind in (dict, list):
        active = set() if active is None else active
        identity = id(value)
        if identity in active:
            raise ValueError('Cyclic transport graph')
        active.add(identity)
        try:
            budget.add(2)
            for index, item in enumerate(value.items() if kind is dict else value):
                if index:
                    budget.add(1)
                if kind is dict:
                    key, child = item
                    if type(key) is not str:
                        raise ValueError('Transport record keys must be strings')
                    if reject_proto and key == '__proto__':
                        raise ValueError('Classic-script payload cannot preserve own __proto__')
                    _charge_string(key, budget)
                    budget.add(1)
                else:
                    child = item
                _charge_graph(child, budget, depth + 1, active, reject_proto)
        finally:
            active.remove(identity)
    else:
        raise ValueError('Non-JSON transport graph value')

def normalized_size(value, max_bytes=None):
    budget = _Budget(_byte_limit(max_bytes))
    _charge_graph(value, budget)
    return budget.total

def _component(value):
    return (type(value) is str and bool(value) and value not in UNSAFE_KEYS
            and len(value.encode('utf-8')) <= WORK_LIMITS['key_utf8_bytes'])

def _path(path):
    if (type(path) is not list or not path or len(path) > WORK_LIMITS['path_depth']
            or not all(_component(key) for key in path)):
        raise ValueError('Invalid transport path')
    return tuple(path)

def _lookup(value, path):
    for key in path:
        if type(value) is not dict or key not in value:
            raise ValueError('Missing transport path')
        value = value[key]
    return value

def _aliases_preflight(payload, aliases, packed_paths=()):
    used = set()
    for alias in aliases:
        if type(alias) is not dict or set(alias) != {'target', 'source'}:
            raise ValueError('Invalid transport alias metadata')
        target, source = _path(alias['target']), _path(alias['source'])
        if (len(target) != 2 or target[0] != 'review_infrastructure_sections'
                or target[1] not in ALIASES or source != (ALIASES[target[1]],)
                or target in used):
            raise ValueError('Unreviewed transport alias')
        parent = _lookup(payload, target[:-1])
        original_source = _lookup(payload, source)
        if (type(parent) is not dict or target[-1] in parent
                or not (type(original_source) is list or source in packed_paths)):
            raise ValueError('Invalid transport alias')
        used.add(target)

def _expanded_charge(payload, tables, maximum):
    budget = _Budget(maximum)
    _charge_graph(payload, budget)
    for table in tables:
        # Replace the null placeholder, then charge restored rows directly.
        budget.total -= 4
        rows = table['rows']
        budget.add(2)
        for index, row in enumerate(rows):
            if index:
                budget.add(1)
            keys = table['schemas'][int(row[0])]
            budget.add(2)
            for cell_index, (key, cell) in enumerate(zip(keys, row[1:])):
                if cell_index:
                    budget.add(1)
                _charge_string(key, budget)
                budget.add(1)
                _charge_graph(cell, budget, len(table['path']) + 2)
    return budget.total

def _v2_preflight(value, maximum):
    # This complete graph pass precedes descriptor handling and all row allocation.
    normalized_size(value, maximum)
    if (set(value) != {'transport_version', 'payload', 'aliases', 'row_tables'}
            or type(value['payload']) is not dict or type(value['aliases']) is not list
            or type(value['row_tables']) is not list):
        raise ValueError('Invalid v2 transport envelope')
    tables = value['row_tables']
    if len(tables) > WORK_LIMITS['tables']:
        raise ValueError('Transport table work limit exceeded')
    paths, row_total, cell_total = set(), 0, 0
    for table in tables:
        if type(table) is not dict or set(table) != {'path', 'schemas', 'rows'}:
            raise ValueError('Invalid transport table metadata')
        path = _path(table['path'])
        if any(path[:len(other)] == other or other[:len(path)] == path for other in paths):
            raise ValueError('Duplicate or overlapping transport paths')
        if _lookup(value['payload'], path) is not None:
            raise ValueError('Transport destination must be null')
        paths.add(path)
        schemas, rows = table['schemas'], table['rows']
        if type(schemas) is not list or not 1 <= len(schemas) <= WORK_LIMITS['schemas_per_table']:
            raise ValueError('Invalid transport schemas')
        seen = set()
        for keys in schemas:
            if (type(keys) is not list or not 1 <= len(keys) <= WORK_LIMITS['keys_per_schema']
                    or not all(_component(key) for key in keys) or len(set(keys)) != len(keys)
                    or tuple(keys) in seen):
                raise ValueError('Invalid transport schema')
            seen.add(tuple(keys))
        if type(rows) is not list or len(rows) < 2:
            raise ValueError('Invalid transport rows')
        row_total += len(rows)
        if row_total > WORK_LIMITS['rows']:
            raise ValueError('Transport row work limit exceeded')
        for row in rows:
            if (type(row) is not list or not row or not _integral(row[0])
                    or row[0] < 0 or row[0] >= len(schemas)):
                raise ValueError('Invalid transport schema index')
            keys = schemas[int(row[0])]
            if len(row) != len(keys) + 1 or any(type(cell) in (dict, list) for cell in row[1:]):
                raise ValueError('Invalid transport row cells')
            cell_total += len(keys)
            if cell_total > WORK_LIMITS['cells']:
                raise ValueError('Transport cell work limit exceeded')
    _aliases_preflight(value['payload'], value['aliases'], paths)
    _expanded_charge(value['payload'], tables, maximum)

def _copy_write(root, original, path, replacement, copied):
    """Copy only the destination's record ancestors, reusing staged copies."""
    parent, source = root, original
    prefix = ()
    for key in path[:-1]:
        prefix += (key,)
        source = source[key]
        if prefix not in copied:
            parent[key] = dict(source)
            copied.add(prefix)
        parent = parent[key]
    parent[path[-1]] = replacement

def _pack_tables(logical):
    tables, totals = [], dict(rows=0, cells=0)
    def visit(record, path=()):
        for key, value in record.items():
            destination = path + (key,)
            if type(value) is dict:
                if len(destination) < WORK_LIMITS['path_depth'] and all(_component(k) for k in destination):
                    visit(value, destination)
                continue
            if (type(value) is not list or len(value) < 2 or len(tables) >= WORK_LIMITS['tables']
                    or len(destination) > WORK_LIMITS['path_depth'] or not all(_component(k) for k in destination)
                    or totals['rows'] + len(value) > WORK_LIMITS['rows']):
                continue
            schemas, schema_ids, packed, cells = [], {}, [], 0
            for row in value:
                if (type(row) is not dict or not row or len(row) > WORK_LIMITS['keys_per_schema']
                        or not all(_component(k) for k in row)
                        or any(type(cell) in (dict, list) for cell in row.values())):
                    break
                keys = tuple(row)
                if keys not in schema_ids:
                    if len(schemas) >= WORK_LIMITS['schemas_per_table']:
                        break
                    schema_ids[keys] = len(schemas)
                    schemas.append(list(keys))
                cells += len(keys)
                if totals['cells'] + cells > WORK_LIMITS['cells']:
                    break
                packed.append([schema_ids[keys], *row.values()])
            else:
                table = dict(path=list(destination), schemas=schemas, rows=packed)
                # Incremental envelope cost: null + descriptor + inter-table comma.
                overhead = 4 + len(compact(table).encode('utf-8')) + bool(tables)
                if overhead < len(compact(value).encode('utf-8')):
                    record[key] = None
                    tables.append(table)
                    totals['rows'] += len(value)
                    totals['cells'] += cells
    visit(logical)
    return tables

def _copy_json_occurrences(value):
    # JSON repeats acyclic shared branches; preserving deepcopy identity would
    # let packing one path replace an unrelated occurrence's array with null.
    if type(value) is dict:
        return {key: _copy_json_occurrences(child) for key, child in value.items()}
    if type(value) is list:
        return [_copy_json_occurrences(child) for child in value]
    return value

def encode_transport(payload, transport_version=2, max_bytes=None):
    if type(payload) is not dict or not _integral(transport_version) or transport_version not in (1, 2):
        raise ValueError('Unsupported transport')
    maximum = _byte_limit(max_bytes)
    # Bound validation before copying. Each reviewed alias has one canonical
    # source and removes at most a second occurrence of that source's data.
    # The exact pre-alias/envelope gates below still enforce maximum itself.
    _charge_graph(payload, _Budget(2 * maximum))
    logical = _copy_json_occurrences(payload)
    aliases = []
    infra = logical.get('review_infrastructure_sections', {})
    for target, source in ALIASES.items():
        if type(infra) is dict and isinstance(infra.get(target), list) and isinstance(logical.get(source), list) and compact(infra[target]) == compact(logical[source]):
            del infra[target]
            aliases.append(dict(target=['review_infrastructure_sections',target],source=[source]))
    # Charge the pre-alias logical graph before replacing any arrays.
    normalized_size(logical, maximum)
    envelope = dict(transport_version=int(transport_version), payload=logical, aliases=aliases)
    if transport_version == 2:
        envelope['row_tables'] = _pack_tables(logical)
        _v2_preflight(envelope, maximum)
    else:
        normalized_size(envelope, maximum)
    return envelope

def decode_transport(value, max_bytes=None):
    if not isinstance(value, dict):
        raise ValueError('Payload must be an object')
    if 'transport_version' not in value:
        return value
    version = value['transport_version']
    if not _integral(version) or version not in (1, 2):
        raise ValueError('Unsupported transport')
    if version == 2:
        _v2_preflight(value, _byte_limit(max_bytes))
        original = value['payload']
        logical, copied = dict(original), {()}
        for table in value['row_tables']:
            rows = [dict(zip(table['schemas'][int(row[0])], row[1:])) for row in table['rows']]
            _copy_write(logical, original, table['path'], rows, copied)
        # Validate all reconstructed sources before any staged alias write.
        _aliases_preflight(logical, value['aliases'])
        for alias in value['aliases']:
            _copy_write(logical, original, alias['target'], _lookup(logical, alias['source']), copied)
        return logical
    if not isinstance(value.get('payload'), dict) or not isinstance(value.get('aliases'), list):
        raise ValueError('Unsupported transport')
    logical = copy.deepcopy(value['payload'])
    used = set()
    for alias in value['aliases']:
        target, source = alias.get('target'), alias.get('source')
        if not isinstance(target,list) or len(target)!=2 or target[0]!='review_infrastructure_sections' or target[1] not in ALIASES or source != [ALIASES[target[1]]] or target[1] in used:
            raise ValueError('Unreviewed transport alias')
        parent = logical.get(target[0])
        if not isinstance(parent,dict) or target[1] in parent or not isinstance(logical.get(source[0]),list):
            raise ValueError('Invalid transport alias')
        used.add(target[1]); parent[target[1]] = logical[source[0]]
    return logical

