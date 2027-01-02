"""Read-only validation of the draft or a local feedback copy. Never imports a decision."""
from pathlib import Path
import collections, json, zipfile, xml.etree.ElementTree as ET, sys, re, hashlib
root=Path(__file__).absolute().parent
draft=root/'outputs'/'review'/'I25-review.xlsx'
def check(good,msg):
    if not good: raise ValueError(msg)
def getxml(z,p):
    return ET.fromstring(z.read(p))
def inspect(path,edited=False):
    data=json.loads((root/'review.json').read_bytes())
    check(data['status']=='HOLD' and all(v is False for v in data['authority'].values()),'authority changed')
    for file,h in data['inputs'].items():
        check(hashlib.sha256((root.parent/file).read_bytes()).hexdigest()==h,'input changed '+file)
    pages=data['pages']
    names=['Review']+[v['name'] for v in pages]
    with zipfile.ZipFile(path) as z:
        files=z.namelist()
        check(len(set(files))==len(files) and sum(x.file_size for x in z.infolist())<25000000,'unexpected package')
        check(not any(re.search('vbaProject|externalLinks|embeddings|connections.xml|activeX|customUI',p,re.I) for p in files),'active content')
        for p in files:
            if p.endswith('.rels'):
                check(all(el.get('TargetMode')!='External' for el in getxml(z,p)),'external link')
        book=getxml(z,'xl/workbook.xml')
        sheets=book.find('{*}sheets')
        check([x.get('name') for x in sheets]==names,'sheet identity')
        check(all(x.get('state','visible')=='visible' for x in sheets),'hidden sheet')
        strings=[]
        if 'xl/sharedStrings.xml' in files:
            strings=[''.join(t.text or '' for t in s.findall('.//{*}t')) for s in getxml(z,'xl/sharedStrings.xml')]
        def cell(c):
            kind=c.get('t','n')
            raw=c.findtext('{*}v')
            if kind=='inlineStr':return ''.join(t.text or '' for t in c.findall('.//{*}t'))
            if raw is None:return ''
            if kind=='s':return strings[int(raw)]
            if kind=='n':return float(raw)
            check(kind=='str','cell type '+kind)
            return raw
        tables=[getxml(z,f) for f in files if re.fullmatch(r'xl/tables/table\d+\.xml',f)]
        check(len(tables)==len(pages) and all(t.find('{*}autoFilter') is not None for t in tables),'filters')
        totals=collections.Counter()
        for i,name in enumerate(names):
            xml=getxml(z,'xl/worksheets/sheet%d.xml'%(i+1))
            pane=xml.findall('.//{*}pane')
            check(len(pane)==1 and pane[0].get('state')=='frozen' and float(pane[0].get('ySplit'))==7,'heading freeze '+name)
            records=xml.findall('.//{*}sheetData/{*}row/{*}c')
            vals={c.get('r'):cell(c) for c in records}
            check(len(vals)==len(records) and vals['B3']==name,'duplicate cell or invalid sheet')
            fs={c.get('r'):c.findtext('{*}f') for c in records if c.find('{*}f') is not None}
            if i:
                view=pages[i-1]
                width=len(view['headers'])
                ref='B7:'+chr(65+width)+str(7+len(view['rows']))
                check(not fs and any(t.get('ref')==ref for t in tables),'table shape '+name)
                def extract(r): return [vals.get(chr(k+66)+str(r),'') for k in range(width)]
                check(extract(7)==view['headers'],'heading mismatch '+name)
                actual=[extract(j+8) for j in range(len(view['rows']))]
                if edited:
                    check(collections.Counter(map(tuple,actual))==collections.Counter(map(tuple,view['rows'])),'edited evidence '+name)
                else:
                    for j,(found,expected) in enumerate(zip(actual,view['rows']),8):
                        check(found==expected,'cell mismatch '+name+' row '+str(j))
                continue
            d=xml.findall('.//{*}dataValidation')
            keys=['Accept design','Revise','Defer']
            check(len(d)==1 and d[0].get('sqref')=='G8:G17' and d[0].get('type')=='list' and d[0].findtext('{*}formula1')=='"'+','.join(keys)+'"','choice validation')
            check(set(fs)=={'C5'}|{'I'+str(j) for j in range(8,18)},'unexpected formulas')
            check(fs['C5']=='COUNTIF(I8:I17,"Open")+COUNTIF(I8:I17,"Add reason")+COUNTIF(I8:I17,"Check choice")','changed count formula')
            check('No choice authorises' in vals['D3'] and vals['C3']=='NGC on hold','hold notice')
            for n,row in enumerate(data['decisions'],8):
                r=str(n)
                check([vals.get(l+r) for l in 'BCDEF']==row,'changed decision '+row[0])
                ch,reason=vals.get('G'+r,''),vals.get('H'+r,'')
                check(fs['I'+r]==f'IF(G{r}="","Open",IF(OR(G{r}="Accept design",G{r}="Revise",G{r}="Defer"),IF(LEN(TRIM(H{r}))=0,"Add reason",IF(G{r}="Accept design","Recorded",G{r})),"Check choice"))','changed feedback formula')
                if not edited:
                    check(not ch and not reason and vals.get('I'+r)=='Open' and vals.get('C5')==10,'draft prefilled')
                check(isinstance(reason,str) and ch in ['']+keys and bool(ch)==bool(reason.strip()),'incomplete choice or reason '+row[0])
                totals[ch or 'Open']+=1
        print('HOLD | 9 sheets |',sum(len(p['rows']) for p in pages),'supporting rows |',dict(totals),'| no decisions imported')
if __name__=='__main__':
    check(len(sys.argv)<=2,'expected at most one feedback copy')
    inspect(draft)
    if len(sys.argv)==2:
        path=Path(sys.argv[1])
        check(path.parent==Path('.') and path.name.lower().endswith('.xlsx'),'use a feedback filename in policy-review')
        inspect(root/path,True)
