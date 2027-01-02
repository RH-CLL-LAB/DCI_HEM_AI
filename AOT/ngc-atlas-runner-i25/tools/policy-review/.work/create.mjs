import {Workbook,SpreadsheetFile,FileBlob} from "@oai/artifact-tool";
import fs from 'node:fs/promises';
import {fileURLToPath} from 'node:url';
import path from 'node:path';
import assert from 'node:assert/strict';
const work=path.dirname(fileURLToPath(import.meta.url)), dir=path.dirname(work);
const output=path.join(dir,"outputs","review");
const pkg=JSON.parse(await fs.readFile(path.join(dir,"review.json"),"utf8"));
assert(pkg.status==="HOLD" && Object.values(pkg.authority).every(x=>x===false));
assert.equal(pkg.decisions.length,10);
const wb=Workbook.create({defaultFont:"Helvetica Neue"});
const ink="#19334D",text="#20394A",slate="#495F70",mute="#5A7182",aqua="#006B68",navy="#173850",line="#CDDBE2",white="#FFFFFF",amber="#FFF1C9",gold="#814200",red="#8B392B",pale="#E4F2F1";
const font=(size=10,color=text,bold=false)=>({name:"Helvetica Neue",size,color,bold});
const col=n=>String.fromCharCode(65+n);
const one=(s,r,v)=>s.getRange(r).values=[[v]];
const formula=(s,r,v)=>s.getRange(r).formulas=[[v]];
const style=(s,r,fmt)=>Object.assign(s.getRange(r).format,fmt);
const last=widths=>col(widths.length);
const views=[];
const names={Review:"I25   /   Decisions for the next Atlas build",Sources:"01   /   Source identity and selection",Bindings:"02   /   Field and event proposals",Measures:"03   /   Numerical measurement policy",Laboratory:"04   /   Laboratory vocabulary checks",Terminology:"05   /   Coding systems and exceptions",Disclosure:"06   /   Collection and disclosure controls",Challenges:"07   /   Findings from competing reviews",Rehearsal:"08   /   Local checks on fictional examples"};
function lineCount(v,width){
  let limit=Math.max(24,width-21),sum=0;
  for(let para of String(v??"").split("\n")){
    let used=0,lines=1;
    for(let w of para.split(/\s+/)){
      let len=[...w].reduce((tot,ch)=>tot+(/[Iil|.,'´:;()1!]/.test(ch)?4:/[MW@%]/.test(ch)?12:/[A-Z0-9]/.test(ch)?8.8:7.3),0);
      if(used && len+used>limit){lines++;used=0}
      while(len>limit){lines++;len-=limit}
      used+=len+4;
    }sum+=lines;
  }return sum;
}
function sheet(name,widths,subtitle,headerRow,headers,data,accent,main=false){
 const s=wb.worksheets.add(name);s.showGridLines=false;s.tabColor=accent;
 const e=last(widths),n=data.length,end=headerRow+n;
 const all=s.getRange('A1:'+e+end);all.format.font=font();all.format.verticalAlignment='center';
 s.getRange("A1:A"+end).format.columnWidth=2.3;
 widths.forEach((v,i)=>{s.getRangeByIndexes(0,i+1,end,1).format.columnWidthPx=v});
 for(let [row,h] of [[1,10],[2,34],[3,25],[4,7],[5,30],[6,9],[7,38]]){
   s.getRange("A"+row+":"+e+row).format.rowHeightPx=h
 }
 one(s,"A2","x");style(s,"A2",{font:font(9,line,true),horizontalAlignment:"center"});
 one(s,"B2",names[name]);style(s,'B2:'+e+'2',{font:font(14,ink,true),verticalAlignment:"center",horizontalAlignment:"left",wrapText:false});
 s.getRange("B2:"+e+2).format.borders={bottom:{style:"thin",color:line}};
 one(s,"B3",name);style(s,'B3',{font:font(10,accent,true)});
 if(!main){
   one(s,"C3","On hold");style(s,'C3',{font:font(10,red,true)});
   one(s,"D3","Review only     /     No approval for collection or release");style(s,"D3",{font:font(10,slate),wrapText:false});
   one(s,"B5",subtitle);style(s,'B5:'+e+'5',{font:font(10,ink),wrapText:false,horizontalAlignment:'left'});
 }
 const hr=s.getRange("B"+headerRow+":"+e+headerRow),br=s.getRange("B"+(headerRow+1)+":"+e+end);
 hr.values=[headers];br.values=data;
 if(!main){
   const t=s.tables.add("B"+headerRow+":"+e+end,true,"Review"+name);
   t.style="TableStyleLight1";t.showFilterButton=true;t.showBandedRows=false;
 }
 hr.format.fill=accent;hr.format.font=font(10,white,true);hr.format.wrapText=true;hr.format.horizontalAlignment='left';
 hr.format.borders={insideVertical:{style:'thin',color:'#9EB8C7'}};
 br.format.wrapText=true;br.format.verticalAlignment='center';br.format.font=font();
 br.format.horizontalAlignment='left';
 for(let i=0;i<n;i++){
   const h=Math.min(300,Math.max(main?92:48,Math.max(...data[i].map((v,j)=>lineCount(v,widths[j]))) * 18+13));
   const row=s.getRangeByIndexes(headerRow+i,1,1,widths.length);
   row.format.rowHeightPx=h;row.format.fill=i%2?"#EFF5F8":white;
 }
 style(s,"B8:B"+end,{font:font(10,accent,true)});
 if(!main){
   style(s,e+"8:"+e+end,{font:font(9,slate)});
 }
 s.freezePanes.freezeRows(headerRow);
 const maxCol={Review:'I',Sources:'H',Bindings:'I',Measures:'J',Laboratory:'I',Terminology:'F',Disclosure:'H',Challenges:'F',Rehearsal:'F'}[name];
 views.push([name,'A1:'+maxCol+(main?11:10)]);
 return s;
}
const entries=pkg.decisions.map(row=>[...row,null,null,null]);
const s=sheet('Review',[69,151,301,325,128,134,193,118],"",7,
  ['ID','Decision','Recommended design','Conditions to retain','See sheet','Your choice','Reason or change','Status'],entries,navy,true);
one(s,'C3','NGC on hold');style(s,'C3',{font:font(10,red,true)});
one(s,'D3','Design review only. No choice authorises collection, deployment, transfer or release.');style(s,'D3',{font:font(10,ink,true),wrapText:false});
one(s,"B5","Open");style(s,'B5',{font:font(10,ink,true)});
formula(s,"C5",'=COUNTIF(I8:I17,"Open")+COUNTIF(I8:I17,"Add reason")+COUNTIF(I8:I17,"Check choice")');
style(s,"C5",{font:font(13,aqua,true),horizontalAlignment:'left'});
one(s,"D5","Choose Accept design, Revise or Defer in G and give a brief reason in H. Leave undecided rows blank.");
style(s,"D5",{font:font(10,slate),wrapText:false});
style(s,"C8:C17",{font:font(10,ink,true)});style(s,"F8:F17",{font:font(10,aqua,true)});
style(s,"G8:H17",{fill:amber,font:font(10,gold)});style(s,'H8:H17',{fill:'#FFFAE9'});s.getRange('G8:H17').format.borders={insideHorizontal:{style:'thin',color:'#E4D4AC'},insideVertical:{style:'thin',color:'#E4D4AC'}};style(s,'G7:H7',{fill:'#805015',font:font(10,white,true)});
style(s,"I8:I17",{fill:pale,font:font(10,aqua,true),horizontalAlignment:"center"});
const choices=['Accept design','Revise','Defer'];
s.getRange('G8:G17').dataValidation={rule:{type:'list',values:choices}};
for(let r=8;r<=17;r++)formula(s,'I'+r,'=IF(G'+r+'="","Open",IF(OR(G'+r+'="Accept design",G'+r+'="Revise",G'+r+'="Defer"),IF(LEN(TRIM(H'+r+'))=0,"Add reason",IF(G'+r+'="Accept design","Recorded",G'+r+')),"Check choice"))');
s.getRange('I8:I17').conditionalFormats.addCustom('=OR($I8="Check choice",$I8="Add reason",$I8="Revise")',{fill:'#FBE2DC',font:{color:red,bold:true}});
s.getRange('I8:I17').conditionalFormats.addCustom('=$I8="Defer"',{fill:'#FAEED2',font:{color:gold,bold:true}});
for(let p of pkg.pages){
  const sh=sheet(p.name,p.widths,p.subtitle,7,p.headers,p.rows,['Measures','Disclosure','Terminology','Rehearsal'].includes(p.name)?aqua:navy);
  const end=7+p.rows.length;
  if(p.name==='Sources')style(sh,'D8:D'+end,{horizontalAlignment:'right',font:font(10,ink,true)});
  const lane={Sources:'C',Bindings:'E',Measures:'G',Laboratory:'C',Disclosure:'G',Rehearsal:'D'}[p.name];
  if(lane)style(sh,lane+'8:'+lane+end,{font:font(10,p.name==='Rehearsal'?aqua:gold,true),fill:p.name==='Rehearsal'?pale:'#FFF6DE'});
}
wb.recalculate();
await fs.mkdir(output,{recursive:true});
console.log((await wb.inspect({kind:"table",range:"Review!B5:I10",include:"values,formulas",tableMaxRows:6,tableMaxCols:8,maxChars:360})).ndjson);
const errors=async book=>(await book.inspect({kind:'match',searchTerm:'#REF!|#DIV/0!|#VALUE!|#NAME\\?|#N/A|#NUM!|#NULL!|#SPILL!|#CALC!',options:{useRegex:true,maxResults:50},maxChars:420})).ndjson;
console.log("Formula scan",await errors(wb));
for(const [name,range] of views){
 const png=await wb.render({sheetName:name,range:range,scale:0.87,format:"png"});
 await fs.writeFile(path.join(work,name+'.png'),new Uint8Array(await png.arrayBuffer()));
}
const dest=path.join(output,"I25-review.xlsx");
const file=await SpreadsheetFile.exportXlsx(wb);
await file.save(dest);
const back=await SpreadsheetFile.importXlsx(await FileBlob.load(dest));
let v=back.worksheets.getItem("Review");back.recalculate();
assert.equal(v.getRange("C5").values[0][0],10);
for(const [choice,reason,status,count] of [["Accept design",null,"Add reason",10],["Accept design","as drafted","Recorded",9],["Revise","test","Revise",9],["Defer","test","Defer",9],["Bad choice","test","Check choice",10],[null,null,"Open",10]]){
 v.getRange("G8:H8").values=[[choice,reason]];back.recalculate();
 assert.equal(v.getRange("I8").values[0][0],status);assert.equal(v.getRange("C5").values[0][0],count);
}
console.log("Reopened, six feedback cases passed",await errors(back));
