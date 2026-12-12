import zipfile,re,sys,json,xml.etree.ElementTree as ET
ns={'m':'http://schemas.openxmlformats.org/spreadsheetml/2006/main'}
z=zipfile.ZipFile(sys.argv[1]); ss=[]
for si in ET.fromstring(z.read('xl/sharedStrings.xml')).findall('m:si',ns):
    ss.append(''.join(t.text or '' for t in si.iter('{%s}t'%ns['m'])))
rows=ET.fromstring(z.read('xl/worksheets/sheet1.xml')).find('m:sheetData',ns)
out={}
for r in rows:
    for c in r:
        v=c.find('m:v',ns)
        if v is None: continue
        val=v.text
        if c.get('t')=='s': val=ss[int(val)]
        out[c.get('r')]=val
json.dump(out,open(sys.argv[2],'w'),ensure_ascii=False)
