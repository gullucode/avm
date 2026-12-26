document.head.append(E('style',{textContent:'table{margin:8px 0;border:1px solid #8886}th{background:#b3261e;color:#fff}td,th{padding:7px 10px;border:1px solid #8884}td.n{text-align:right;font-variant-numeric:tabular-nums}tr:nth-child(even) td{background:#8881}tr.h td{background:#b3261e22}h2{border-bottom:3px solid #b3261e;padding-bottom:6px}nav b{display:block;margin:10px 3px 2px}'}));
const base=table;table=(h,r)=>{const t=base(h,r);for(const c of t.querySelectorAll('td'))if(/^-?[\d,]+\.\d\d$/.test(c.textContent))c.className='n';return t};
const month1=()=>today().slice(0,8)+'01',date=v=>Object.assign(inp('','date'),{value:v}),m=p=>rs(p);
voucher=async function(id){await fill();const old=id?await api('voucher/'+id):null;let uid=crypto.randomUUID();
 const type=sel(['Payment','Receipt','Contra','Journal','Sales','Purchase','Debit Note','Credit Note'].map(x=>[x,x])),d=date(old?.v.date||today()),nar=inp('Narration'),body=E('div');
 nar.value=old?.v.narration||'';if(old){type.value=old.v.type;type.disabled=true}let collect;
 const draw=()=>{body.replaceChildren();const rows=[],box=E('div'),sum=E('h3'),isInv=['Sales','Purchase'].includes(type.value);
  if(!isInv){const add=e=>{const k=sel([['1','Dr'],['-1','Cr']]),l=sel(D.ledgers.map(x=>[x.id,x.name])),a=inp('Amount','number');if(e){k.value=e.amount>0?'1':'-1';l.value=e.ledger_id;a.value=Math.abs(e.amount)/100}rows.push([k,l,a]);box.append(E('div',{},k,l,a))};
   if(old)old.entries.forEach(add);else{add();add();rows[1][0].value='-1'}body.append(box,btn('Add line',()=>add()));
   collect=()=>['vouchers',{lines:rows.filter(x=>x[2].value).map(([k,l,a])=>[l.value,k.value=='1'?a.value:'-'+a.value])}];return}
  const inv=old?.invoice[0],sale=type.value=='Sales',home=S.company[0]?.gstin.slice(0,2);
  const party=sel([['','Choose party'],...S.parties.map(p=>[p.ledger_id,p.name])]),no=inp('Invoice number'),pos=inp('Place of supply code');
  if(inv){party.value=inv.party_id;no.value=inv.number;pos.value=inv.pos}
  const calc=()=>{let t=0,x=0;for(const f of rows){const a=f.qty.value*f.rate.value*(1-f.discount.value/100);f.out.textContent=' ₹'+a.toFixed(2);t+=a;x+=a*f.gst.value/100}sum.textContent=`Taxable ₹${t.toFixed(2)}   GST ₹${x.toFixed(2)}   Total ₹${(t+x).toFixed(2)}`};
  party.onchange=()=>pos.value=sale?S.parties.find(p=>p.ledger_id==party.value)?.state||'':home||'';
  const add=v=>{const[f,els]=form([['item','Item'],['hsn','HSN/SAC'],['unit','Unit',['NOS','MTR','KG','SET','BOX','JOB']],['qty','Qty','number'],['rate','Rate','number'],['discount','Discount %','number'],['gst','GST %','number']]);
   if(v)for(const k in f)f[k].value=v[k];f.item.setAttribute('list','il');f.item.onchange=()=>{const i=S.items.find(i=>i.name==f.item.value);if(i)for(const k of['hsn','unit','gst'])f[k].value=i[k]};
   f.out=E('b');rows.push(f);const line=E('div',{oninput:calc},...els,f.out,btn('Remove',()=>{rows.splice(rows.indexOf(f),1);line.remove();calc()}));box.append(line)};
  if(old)old.lines.forEach(add);else add();calc();
  body.append(E('datalist',{id:'il'},...S.items.map(i=>E('option',{value:i.name}))),field('Party',party),field('Invoice number',no),field('Place of supply',pos),box,btn('Add item',()=>add()),sum);
  collect=()=>['invoices',{kind:type.value,party_id:party.value,number:no.value,pos:pos.value,items:rows.map(f=>Object.fromEntries(['item','hsn','unit','qty','rate','discount','gst'].map(k=>[k,f[k].value])))}]};
 type.onchange=draw;draw();
 show(old?'Edit '+old.v.number:'Voucher entry',field('Type',type),field('Date',d),body,field('Narration',nar),btn(old?'Save changes':'Save voucher',async()=>{const[u,x]=collect();const r=await api(u,{...x,uid,replaces:id||null,type:type.value,date:d.value,narration:nar.value});alert('Saved '+r.number);await fill();old?daybook():voucher()}))};
daybook=async function(){await fill();show('Day book (latest 200)',table(['Date','Number','Type','Amount','Narration','Action'],D.vouchers.map(v=>[v.date,v.number,v.type,m(v.total),v.narration,v.cancelled?'Cancelled':E('span',{},btn('Edit',()=>voucher(v.id)),btn('Cancel',async()=>{const reason=prompt('Reason for cancelling?');if(reason){await api(`vouchers/${v.id}/cancel`,{reason});daybook()}}))])))};
function period(title,extra,render){const a=date(today().slice(0,4)-(today().slice(5,7)<'04'?1:0)+'-04-01'),b=date(today()),out=E('div'),run=async()=>out.replaceChildren(await render(a.value,b.value));
 show(title,...extra,field('From',a),field('To',b),btn('Show',run),btn('Print',()=>print()),out);run()}
function register(type){period(type+' register',[],async(a,b)=>{const r=(await api(`book?since=${a}&upto=${b}`)).filter(x=>x.type==type);
 return table(['Date','Number','Ledger','Debit','Credit','Narration'],r.map(x=>[x.date,x.number,x.name,x.amount>0?m(x.amount):'',x.amount<0?m(-x.amount):'',x.narration]))})}
function ledgerReport(){const l=sel(D.ledgers.map(x=>[x.id,x.name]));period('Ledger account',[field('Ledger',l)],async(a,b)=>{const all=await api(`book?since=0000-01-01&upto=${b}`),mine=all.filter(x=>x.ledger_id==l.value);
 let bal=D.ledgers.find(x=>x.id==l.value).opening+mine.filter(x=>x.date<a).reduce((s,x)=>s+x.amount,0);const dc=v=>m(Math.abs(v))+(v<0?' Cr':' Dr'),rows=[[a,'','Opening balance','','',dc(bal)]];
 for(const x of mine.filter(x=>x.date>=a)){bal+=x.amount;const other=all.filter(y=>y.id==x.id&&y.ledger_id!=x.ledger_id).map(y=>y.name).join(', ');rows.push([x.date,x.number,x.type+': '+other,x.amount>0?m(x.amount):'',x.amount<0?m(-x.amount):'',dc(bal)])}
 rows.push(['','','Closing balance','','',dc(bal)]);return table(['Date','Number','Particulars','Debit','Credit','Balance'],rows)})}
function invoiceReport(kind){period(kind+' register and HSN summary',[],async(a,b)=>{const r=await api(`registers?kind=${kind}&since=${a}&upto=${b}`);
 return E('div',{},table(['Date','Invoice','Party','GSTIN','Taxable','CGST','SGST','IGST','Total'],r.register.map(x=>[x.date,x.number,x.party,x.gstin,...['taxable','cgst','sgst','igst','total'].map(k=>m(x[k]))])),
 table(['HSN','Unit','GST %','Qty','Taxable','CGST','SGST','IGST'],r.hsn.map(x=>[x.hsn,x.unit,x.gst,x.qty,...['taxable','cgst','sgst','igst'].map(k=>m(x[k]))])))})}
async function assets(){const d=await api('reports?upto='+today()),[rows,t]=section(d.all.filter(x=>x.nature=='asset'),1);show('Assets report',btn('Print',()=>print()),grid(['Asset','Amount ₹'],[...rows,{h:1,c:['Total assets',m(t)]}]))}
function threeB(){const mm=inp('','month'),out=E('div');mm.value=today().slice(0,7);const run=async()=>{const r=await api('gstr3b?month='+mm.value),row=(n,o)=>[n,...['igst','cgst','sgst'].map(k=>m(o[k]))];
 out.replaceChildren(table(['GSTR-3B working','IGST','CGST','SGST'],[row('Output tax on sales',r.output),row('Input credit on purchases',r.input),row('Tax payable in cash',r.payable),row('Credit carried forward',r.carry)]),E('p',{},`Outward taxable value ₹${m(r.output.taxable)}. This month only: earlier credit, reverse charge, blocked credit, interest and GSTR-2B matching are not included.`))};
 show('GSTR-3B working',field('Month',mm),btn('Show',run),btn('Print',()=>print()),out);run()}
const oldExchange=exchange;exchange=function(){oldExchange();const f=Object.assign(inp('','file'),{accept:'.json'});
 [...M.querySelectorAll('h3')].slice(1).forEach(h=>h.remove());M.querySelector('input[type=file]').remove();[...M.querySelectorAll('button')].find(b=>b.textContent=='Import').remove();
 M.append(E('h3',{},'Upload backup (.json)'),E('p',{},'This replaces all current data. A safety copy is saved in the backups folder first.'),f,btn('Upload and restore',async()=>{if(!f.files[0])return alert('Choose a file');if(prompt('Type REPLACE to continue')!='REPLACE')return;await api('restore',JSON.parse(await f.files[0].text()));alert('Data restored');start()}))};
start=async function(){await fill();const menu={Entry:[['Voucher (F2)',()=>voucher()],['Day book',daybook]],Masters:[['Parties',parties],['Stock items',items],['Ledgers',ledgers],['Company',company],['Users',users]],
 Accounts:[['Ledger account',ledgerReport],['Trial balance',()=>report('tb')],['Profit and loss',()=>report('pl')],['Balance sheet',()=>report('bs')],['Assets',assets]],
 Registers:[['Sales',()=>invoiceReport('Sales')],['Purchase',()=>invoiceReport('Purchase')],...['Payment','Receipt','Contra','Journal'].map(t=>[t,()=>register(t)])],
 GST:[['GSTR-3B working',threeB],['GST CSV',gstReport]],Data:[['Backup / Import / Export',()=>exchange()]]};
 N.replaceChildren(...Object.entries(menu).flatMap(([h,l])=>[E('b',{},h),...l.map(([t,f])=>btn(t,f))]));voucher()};
onkeydown=e=>{if(e.key=='F2'&&D){e.preventDefault();voucher()}};

