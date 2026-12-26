let S;
document.head.append(E('style',{textContent:'input,select{max-width:200px}.cols{display:flex;gap:24px;flex-wrap:wrap}.cols>div{flex:1;min-width:280px}tr.h td{font-weight:700}@media print{nav,header,button,input,select{display:none}}'}));
const fill=async()=>{D=await api('data');S=await api('masters')};
const field=(label,el)=>E('label',{style:'display:inline-block;margin:4px'},E('div',{},label),el);
function form(defs){const f={},els=defs.map(([k,l,t])=>field(l,f[k]=Array.isArray(t)?sel(t.map(x=>[x,x])):inp('',t||'text')));return[f,els,()=>Object.fromEntries(Object.entries(f).map(([k,e])=>[k,e.value]))]}
const show=(title,...k)=>M.replaceChildren(E('h2',{},title),...k);
start=async function(){await fill();N.replaceChildren(...[['Voucher (F2)',voucher],['Sales invoice',()=>invoice('Sales')],['Purchase invoice',()=>invoice('Purchase')],['Parties',parties],['Stock items',items],['Ledgers',ledgers],['Day book',daybook],['Trial balance',()=>report('tb')],['Profit and loss',()=>report('pl')],['Balance sheet',()=>report('bs')],['GST and HSN',gstReport],['Company',company],['Users',users],['Export / Import',exchange],['Backup',backup]].map(([t,f])=>btn(t,f)));voucher()};
const plain=voucher;voucher=function(){plain();const s=M.querySelector('select');[...s.options].filter(o=>o.value=='Sales'||o.value=='Purchase').forEach(o=>o.remove())};
function company(){const[f,els,val]=form([['gstin','Your GSTIN'],['address','Address']]);Object.assign(f.gstin,{value:S.company[0]?.gstin||''});f.address.value=S.company[0]?.address||'';
 show('Company',...els,btn('Save company',async()=>{await api('company',val());await fill();alert('Saved')}))}
function parties(){const[f,els,val]=form([['type','Type',['Customer','Vendor']],['name','Name'],['gstin','GSTIN (blank if unregistered)'],['state','State code (Bihar 10, Delhi 07)'],['address','Address'],['bank','Bank name'],['account','Account number'],['ifsc','IFSC']]);
 show('Customers and vendors',...els,btn('Save party',async()=>{await api('parties',val());await fill();parties()}),E('p',{},'To edit, click Edit, change and save. Changing the name creates a new party.'),
 table(['Name','GSTIN','State','Bank','Account','IFSC',''],S.parties.map(p=>[p.name,p.gstin,p.state,p.bank,p.account,p.ifsc,btn('Edit',()=>{for(const k in f)if(p[k]!=null)f[k].value=p[k];f.type.value=D.groups.find(g=>g.id==D.ledgers.find(l=>l.id==p.ledger_id).group_id).name=='Sundry Debtors'?'Customer':'Vendor'})])))}
function items(){const[f,els,val]=form([['name','Item or service'],['hsn','HSN/SAC'],['unit','Unit',['NOS','MTR','KG','SET','BOX','JOB']],['gst','GST %'],['rate','Rate','number']]);
 show('Stock items',...els,btn('Save item',async()=>{await api('items',val());await fill();items()}),table(['Item','HSN/SAC','Unit','GST %','Rate'],S.items.map(i=>[i.name,i.hsn,i.unit,i.gst,i.rate])))}
function invoice(kind){let uid=crypto.randomUUID();const rows=[],box=E('div'),sum=E('h3');
 const party=sel([['','Choose party'],...S.parties.map(p=>[p.ledger_id,p.name])]),no=inp(''),d=inp('','date'),pos=inp(''),nar=inp('');d.value=today();
 const home=S.company[0]?.gstin.slice(0,2);
 const calc=()=>{let t=0,x=0;for(const r of rows){const a=r.qty.value*r.rate.value*(1-r.discount.value/100);r.out.textContent=' Taxable ₹'+a.toFixed(2);t+=a;x+=a*r.gst.value/100}
  const s=S.parties.find(p=>p.ledger_id==party.value),inter=(kind=='Sales'?pos.value:s?.state)!=home;sum.textContent=`Taxable ₹${t.toFixed(2)} | ${inter?'IGST':'CGST + SGST'} ₹${x.toFixed(2)} | Total ₹${(t+x).toFixed(2)} (approx.)`};
 party.onchange=()=>{const s=S.parties.find(p=>p.ledger_id==party.value);pos.value=kind=='Sales'?s?.state||'':home||'';calc()};pos.oninput=calc;
 const add=()=>{const[f,els]=form([['item','Item'],['hsn','HSN/SAC'],['unit','Unit',['NOS','MTR','KG','SET','BOX','JOB']],['qty','Qty','number'],['rate','Rate','number'],['discount','Discount %','number'],['gst','GST %','number']]);
  f.item.setAttribute('list','il');f.item.onchange=()=>{const i=S.items.find(i=>i.name==f.item.value);if(i)for(const k of['hsn','unit','rate','gst'])f[k].value=i[k];calc()};
  f.out=E('b');rows.push(f);const line=E('div',{oninput:calc},...els,f.out,btn('Remove',()=>{rows.splice(rows.indexOf(f),1);line.remove();calc()}));box.append(line)};add();
 show(kind+' invoice',E('datalist',{id:'il'},...S.items.map(i=>E('option',{value:i.name}))),field('Party',party),field('Invoice number',no),field('Date',d),field('Place of supply (state code)',pos),box,btn('Add item',add),sum,field('Narration',nar),
 btn('Save invoice',async()=>{const r=await api('invoices',{uid,kind,party_id:party.value,number:no.value,date:d.value,pos:pos.value,narration:nar.value,items:rows.map(f=>Object.fromEntries(['item','hsn','unit','qty','rate','discount','gst'].map(k=>[k,f[k].value])))});alert('Saved '+r.number);await fill();invoice(kind)}))}
const grid=(h,rows)=>{const t=table(h,rows.map(r=>r.c));rows.forEach((r,i)=>{if(r.h)t.rows[i+1].className='h'});return t};
function section(list,sign){const out=[];let total=0;for(const g of[...new Set(list.map(x=>x.grp))]){const l=list.filter(x=>x.grp==g&&x.bal),s=l.reduce((a,x)=>a+x.bal*sign,0);if(!l.length)continue;total+=s;out.push({h:1,c:[g,rs(s)]},...l.map(x=>({c:['\u2003'+x.name,rs(x.bal*sign)]})))}return[out,total]}
async function report(kind){const d=inp('','date'),out=E('div');d.value=today();const run=async()=>{const r=await api('reports?upto='+d.value),H=['Particulars','Amount ₹'],T=(n,v)=>({h:1,c:[n,rs(v)]});
 if(kind=='tb'){const rows=[];for(const g of[...new Set(r.trial.map(x=>x.grp))]){const l=r.trial.filter(x=>x.grp==g),dr=l.reduce((a,x)=>a+Math.max(x.bal,0),0),cr=l.reduce((a,x)=>a-Math.min(x.bal,0),0);rows.push({h:1,c:[g,rs(dr),rs(cr)]},...l.map(x=>({c:['\u2003'+x.name,x.bal>0?rs(x.bal):'',x.bal<0?rs(-x.bal):'']})))}
  out.replaceChildren(grid(['Particulars','Debit ₹','Credit ₹'],[...rows,{h:1,c:['Grand total',rs(r.debit),rs(r.credit)]}]))}
 else if(kind=='pl'){const part=(g,s)=>section(r.pl.filter(x=>x.grp==g),s);const[a,sales]=part('Sales Accounts',-1),[b,pur]=part('Purchase Accounts',1),[c,dir]=part('Direct Expenses',1),[e,oth]=part('Other Income',-1),[f,ind]=part('Indirect Expenses',1),gp=sales-pur-dir;
  out.replaceChildren(grid(H,[...a,...b,...c,T('Gross profit (without closing stock)',gp),...e,...f,T('Net profit / (loss)',gp+oth-ind)]))}
 else{const[l,lt]=section(r.all.filter(x=>x.nature=='liability'),-1),[a,at]=section(r.all.filter(x=>x.nature=='asset'),1),diff=r.opening_difference;
  out.replaceChildren(E('div',{className:'cols'},E('div',{},E('h3',{},'Liabilities'),grid(H,[...l,T('Profit and loss account',r.retained),...(diff>0?[T('Difference in opening balances',diff)]:[]),T('Total',lt+r.retained+Math.max(diff,0))])),E('div',{},E('h3',{},'Assets'),grid(H,[...a,...(diff<0?[T('Difference in opening balances',-diff)]:[]),T('Total',at-Math.min(diff,0))]))))}};
 show({tb:'Trial balance',pl:'Profit and loss account',bs:'Balance sheet'}[kind],field('As on',d),btn('Show',run),btn('Print',()=>print()),out);run()}
function gstReport(){const kind=sel([['Sales','Sales'],['Purchase','Purchase']]),a=inp('','date'),b=inp('','date'),out=E('div');a.value=today().slice(0,8)+'01';b.value=today();
 const money=['taxable','cgst','sgst','igst','total'];
 const block=(title,rows)=>{const keys=Object.keys(rows[0]||{}),text=rows.map(r=>keys.map(k=>money.includes(k)?(r[k]/100).toFixed(2):r[k]));
  const csv=()=>E('a',{download:title+'.csv',href:URL.createObjectURL(new Blob([[keys,...text].map(r=>r.map(v=>`"${String(v).replace(/^[=+@-]/,"'$&").replace(/"/g,'""')}"`).join()).join('\n')]))}).click();
  return E('div',{},E('h3',{},title),...(rows.length?[table(keys,text),btn('Download CSV',csv)]:['No invoices in this period.']))};
 show('GST registers and HSN summary',field('Type',kind),field('From',a),field('To',b),btn('Show',async()=>{const r=await api(`registers?kind=${kind.value}&since=${a.value}&upto=${b.value}`);out.replaceChildren(block(kind.value+' register',r.register),block(kind.value+' HSN summary',r.hsn))}),out)}
function exchange(){const file=inp('','file');file.accept='.json';
 const get=async(f,name)=>{const r=await fetch('/api/export/'+f,{headers:{'x-token':token}});if(!r.ok)return alert('Export failed (administrator only, or log in again)');E('a',{href:URL.createObjectURL(await r.blob()),download:today()+'-'+name}).click()};
 show('Export / Import',E('h3',{},'Export'),btn('For Tally (XML)',()=>get('tally','tally.xml')),btn('For Busy (CSV files)',()=>get('busy','busy.zip')),btn('For AVM ERP (full data)',()=>get('avm','avm-data.json')),
 E('h3',{},'Import AVM ERP data into a new installation'),file,btn('Import',async()=>{if(!file.files[0])return alert('Choose the .json file');if(!confirm('Import this data?'))return;await api('import',JSON.parse(await file.files[0].text()));await fill();alert('Imported')}))}

