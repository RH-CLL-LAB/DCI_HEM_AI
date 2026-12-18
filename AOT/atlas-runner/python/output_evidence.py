from pathlib import Path

def confined_path(root, relative):
    root = Path(root).resolve()
    relative = str(relative).replace('\\', '/')
    if Path(relative).is_absolute() or ':' in relative or '..' in relative.split('/'):
        raise ValueError('Output path escapes selected run')
    path = (root / relative).resolve()
    if not path.is_relative_to(root):
        raise ValueError('Output path escapes selected run')
    return path

