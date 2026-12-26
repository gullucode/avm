let X,company_=sessionStorage.co||'';
const rawFetch=fetch;window.fetch=(u,o={})=>rawFetch(u,{...o,headers:{...o.headers,'x-company':company_}});
const load=async()=>{await fill();X=await api('extra')},info=(k,i)=>X.details[k+':'+i]||{};
const oldLogin=login;login=function(){oldLogin();const c=Object.assign(inp('Company code (blank = first company)'),{value:company_});c.style.maxWidth='280px';c.oninput=()=>{company_=sessionStorage.co=c.value.trim()};M.children[0].after(E('div',{},c,E('p',{},'New company: type a new code, then use "First run".')))};
function editor(title,kind,defs,heads,rows,search){let id=0;const[f,els,val]=form(defs),list=E('div'),q=inp('Search: type one or more words');
 const draw=()=>{const w=q.value.toLowerCase().split(/\s+/).filter(Boolean);list.replaceChildren(table([...heads,''],rows.filter(r=>w.every(x=>r.cells.join(' ').toLowerCase().includes(x))).map(r=>[...r.cells,r.id?btn('Alter',()=>{id=r.id;for(const k in f)f[k].value=r.data[k]??'';scrollTo(0,0)}):''])))};
 q.oninput=draw;show(title,...els,btn('Save',async()=>{await api('master/'+kind,{...val(),id});await load();screens[kind]()}),btn('Clear / New',()=>screens[kind]()),...(search?[E('div',{},q)]:[]),list);draw();return f}
const mains=()=>X.groups.filter(g=>!g.parent);
ledgers=async function(){await load();const gname=i=>X.groups.find(g=>g.id==i).name;
 const f=editor('Ledgers and parties','ledger',[['name','Ledger name'],['group_id','Under group',['x']],['opening','Opening (Dr +, Cr -)','number'],['gstin','GSTIN'],['state','State code'],['pan','PAN'],['address','Address'],['contact','Contact person'],['phone','Phone'],['email','Email'],['msme','MSME type',['Not MSME','Micro','Small','Medium']],['udyam','Udyam number'],['days','Credit days','number'],['bank','Bank name'],['account','Account number'],['ifsc','IFSC']],['Name','Group','Opening','GSTIN','MSME'],
 D.ledgers.map(l=>{const p=S.parties.find(p=>p.ledger_id==l.id)||{},x=info('ledger',l.id);return{id:l.id,data:{msme:'Not MSME',...x,...p,name:l.name,group_id:l.group_id,opening:l.opening/100},cells:[l.name,gname(l.group_id),rs(l.opening),p.gstin||'',x.msme||'']}}),true);
 f.group_id.replaceChildren(...X.groups.map(g=>E('option',{value:g.id},g.parent?g.parent+' › '+g.name:g.name)))};parties=ledgers;
async function groups(){await load();editor('Account groups','group',[['name','Group name'],['parent','Under main group',mains().map(g=>g.name)]],['Group','Under'],X.groups.map(g=>({id:g.parent&&g.id,data:g,cells:[g.name,g.parent||'Main group']})),true)}
items=async function(){await load();const f=editor('Stock items','item',[['name','Item or service'],['group','Stock group'],['hsn','HSN/SAC'],['unit','Unit',['NOS','MTR','KG','SET','BOX','JOB']],['gst','GST %']],['Item','Stock group','HSN','Unit','GST %'],S.items.map(i=>({id:i.id,data:{...info('item',i.id),...i},cells:[i.name,info('item',i.id).group||'',i.hsn,i.unit,i.gst]})),true);
 f.group.setAttribute('list','sg');M.append(E('datalist',{id:'sg'},...[...new Set(S.items.map(i=>info('item',i.id).group).filter(Boolean))].map(v=>E('option',{value:v}))))};
company=async function(){await load();const f=editor('Company details','company',[['name','Company name'],['address','Address'],['gstin','GSTIN'],['pan','PAN'],['cin','CIN'],['udyam','MSME / Udyam number'],['phone','Phone'],['email','Email'],['bank','Bank name'],['branch','Branch'],['account','Account number'],['ifsc','IFSC']],[],[]);
 const d={...info('company',1),gstin:S.company[0]?.gstin,address:S.company[0]?.address};for(const k in f)f[k].value=d[k]||''};
const screens={ledger:()=>ledgers(),group:groups,item:()=>items(),company:()=>company()};
daybook=async function(){period('Day book',[],async(a,b)=>{const r=await api(`book?since=${a}&upto=${b}`),v=Object.values(Object.groupBy(r,x=>x.id));
 return table(['Date','Number','Type','Particulars','Amount','Action'],v.map(l=>{const x=l[0];return[x.date,x.number,x.type,l.map(y=>y.name).join(', '),rs(l.reduce((s,y)=>s+Math.max(y.amount,0),0)),E('span',{},btn('Alter',()=>voucher(x.id)),btn('Cancel',async()=>{const reason=prompt('Reason for cancelling?');if(reason){await api(`vouchers/${x.id}/cancel`,{reason});daybook()}}))]}))})};
const csvSave=(name,rows)=>E('a',{download:name+'.csv',href:URL.createObjectURL(new Blob(['\ufeff'+rows.map(r=>r.map(v=>`"${String(v??'').replace(/^[=+@]|^-(?!\d)/,"'$&").replace(/"/g,'""')}"`).join()).join('\n')]))}).click();
const day=s=>new Date(s).toLocaleDateString('en-GB',{day:'numeric',month:'short',year:'numeric'});
ledgerReport=async function(){await load();const l=sel([]),find=inp('Search ledger'),mode=sel([['simple','Simple'],['detail','Detailed (with inventory)']]);
 const fillList=()=>{const w=find.value.toLowerCase().split(/\s+/);l.replaceChildren(...D.ledgers.filter(x=>w.every(y=>x.name.toLowerCase().includes(y))).map(x=>E('option',{value:x.id},x.name)))};find.oninput=fillList;fillList();
 period('Ledger account',[field('Search',find),field('Ledger',l),field('Format',mode)],async(a,b)=>{const led=D.ledgers.find(x=>x.id==l.value);if(!led)return'No ledger found';
 const full=mode.value=='detail',all=await api(`book?since=0000-01-01&upto=${b}`),co=info('company',1),c=S.company[0]||{},p={...info('ledger',led.id),...S.parties.find(p=>p.ledger_id==led.id)};
 const short=d=>day(d).replace(/ /g,'-').replace(/-\d\d(\d\d)$/,'-$1'),side=(v)=>[v>0?rs(v):'',v<0?rs(-v):''];
 let bal=led.opening;for(const x of all)if(x.ledger_id==led.id&&x.date<a)bal+=x.amount;
 let dr=Math.max(bal,0),cr=Math.max(-bal,0);const rows=[[short(a),(bal<0?'By':'To')+' Opening Balance','','',...side(bal)]];
 for(const x of all.filter(x=>x.ledger_id==led.id&&x.date>=a)){bal+=x.amount;x.amount>0?dr+=x.amount:cr-=x.amount;
  const other=all.filter(y=>y.id==x.id&&y.ledger_id!=led.id&&y.amount*x.amount<0);
  rows.push([short(x.date),(x.amount>0?'To ':'By ')+(other.length>1?'(as per details)':other[0]?.name||''),x.type,x.number,...side(x.amount)]);
  if(!full)continue;const sub=t=>rows.push(['','\u2003\u2003'+t,'','','','']);
  if(other.length>1)for(const y of other)sub(`${y.name}  ${rs(Math.abs(y.amount))}`);
  for(const n of X.lines.filter(n=>n.voucher_id==x.id)){const i=S.items.find(i=>i.name==n.item),g=i&&info('item',i.id).group;sub(`${n.item}${g?' ['+g+']':''}  ${n.qty} ${n.unit} @ ${n.rate} = ${rs(n.taxable)}`)}
  if(x.narration)sub('Narration: '+x.narration)}
 const total=Math.max(dr,cr);
 rows.push(['','','','',rs(dr),rs(cr)],['',(bal>0?'By':'To')+' Closing Balance','','',...side(-bal)],['','Total','','',rs(total),rs(total)]);
 const join=(...v)=>v.filter(Boolean).join('   ');
 const head=[co.name||'Company name not set',c.address,join(c.gstin&&'GSTIN: '+c.gstin,co.pan&&'PAN: '+co.pan,co.udyam&&'Udyam: '+co.udyam),join(co.phone,co.email),led.name,'Ledger Account',p.address,join(p.gstin&&'GSTIN: '+p.gstin,p.pan&&'PAN: '+p.pan,p.udyam&&`MSME (${p.msme}): ${p.udyam}`),`${short(a)} to ${short(b)}`].filter(Boolean),cols=['Date','Particulars','Vch Type','Vch No.','Debit','Credit'];
 const foot=join(co.bank&&'Bank: '+co.bank,co.branch&&'Branch: '+co.branch,co.account&&'A/c No: '+co.account,co.ifsc&&'IFSC: '+co.ifsc);
 const t=table(cols,rows);t.classList.add('ledger');
 return E('div',{},btn('Print / Save PDF',()=>print()),btn('Download CSV (Excel)',()=>csvSave(led.name+' ledger',[...head.map(h=>[h]),cols,...rows,[foot]])),E('div',{className:'lh'},...head.map((h,i)=>E('div',{className:i==0||h==led.name?'big':''},h))),E('div',{className:'scroll'},t),E('p',{},foot))})};
const oldStart=start;start=async function(){await load();await oldStart();$('header').textContent=info('company',1).name||'AVM FIRE SOLUTION ERP';
 const after=(label,...b)=>[...N.querySelectorAll('button')].find(x=>x.textContent==label).after(...b);
 after('Ledgers',btn('Account groups',groups));after('Journal',...['Debit Note','Credit Note'].map(t=>btn(t,()=>register(t))));
 [...N.querySelectorAll('button')].filter(x=>x.textContent=='Parties').forEach(x=>x.remove());N.append(btn('Log out / Change company',()=>{token=sessionStorage.t='';login()}))};
document.head.append(E('style',{textContent:`
:root{color-scheme:light}*{box-sizing:border-box}body{background:#fff;color:#222;font:14px/1.4 "Segoe UI",system-ui,sans-serif}
header{background:#b3261e;color:#fff;font-size:18px;position:sticky;top:0;z-index:2}
#app{display:flex;flex-wrap:nowrap;align-items:flex-start}nav{width:200px;flex:none;background:#fdf1f0;border-right:1px solid #f0cfcc;min-height:100vh}
nav b{color:#b3261e;font-size:11px;text-transform:uppercase}nav button{background:none;border:0;border-radius:6px;color:#222;width:100%;text-align:left}
nav button:hover{background:#b3261e;color:#fff}main{min-width:0;flex:1;padding:16px}h2{color:#b3261e;margin-top:0}
input,select{border:1px solid #d5b5b2;border-radius:6px;background:#fff;color:#222}input:focus,select:focus{outline:2px solid #b3261e}
main button{background:#b3261e;color:#fff;border:0;border-radius:6px;padding:7px 14px;cursor:pointer}
table{background:#fff}th{background:#b3261e;color:#fff}tr:nth-child(even) td{background:#fdf6f5}
.scroll{overflow-x:auto}.lh{text-align:center;margin:10px}.lh .big{font-weight:700;font-size:17px}
.ledger td{border-width:0 1px;padding:3px 8px}.ledger td:nth-child(2){width:45%;white-space:pre-wrap}.ledger tr:last-child td{font-weight:700;border-top:2px solid #222;border-bottom:3px double #222}
@media(max-width:700px){#app{display:block}nav{width:100%;min-height:0;display:flex;overflow-x:auto;white-space:nowrap;border:0}nav b{display:none}nav button{width:auto;flex:none}
main{padding:10px}main table{display:block;overflow-x:auto}input,select{max-width:100%;font-size:16px}}
@media print{header,nav,label,button,h2,input,select{display:none!important}main{padding:0}th{background:#fff;color:#000;border-bottom:2px solid #000}tr:nth-child(even) td{background:#fff}table,main table{display:table;width:100%;font-size:11px}.scroll{overflow:visible}}
`}));
token?start():login();
