/* v14c: opening stock (godown count sheet) and opening balances (parties, cash and bank) for items and parties already in the list.
   Copyright (c) 2026 Manesh Kumar. Licensed under FSL-1.1-ALv2 (see LICENSE.md). */
(function(){
 function E(s){return esc(s==null?'':String(s))}
 function rsx(n){return 'Rs '+fm(n)}
 function errs(r){var h='';
  if(r.errors&&r.errors.length)h+='<div class="msg e"><b>Nothing saved. Fix these rows:</b><br>'+r.errors.map(E).join('<br>')+(r.more_errors?'<br>... and '+r.more_errors+' more':'')+'</div>';
  return h}
 function sumbox(){api('GET','/api/opening/summary').then(function(s){var el=$('opsum');if(!el)return;
  el.innerHTML='<b>In the books so far:</b> stock '+rsx(s.stock)+' &middot; parties owe us '+rsx(s.receivable)+' &middot; we owe parties '+rsx(s.payable)+
   ' &middot; cash and bank '+rsx(s.cash_bank)+(+s.other?' &middot; other '+rsx(s.other):'')+' &middot; <b>opening capital '+rsx(s.capital)+'</b>'}).catch(function(){})}
 function stockOut(r){var h='';
  if(r.ok){h+='<div class="msg k">'+(r.dry_run?'File is fine. Press Import to save. ':'Saved as '+E(r.vno)+'. ')+r.items+' items'+(r.new_items?' ('+r.new_items+' new)':'')+
   ' into '+E(r.godown)+', total qty '+fm(r.qty)+', value '+rsx(r.value)+'. Not counted / zero: '+r.not_counted+'.</div>'}
  h+=errs(r);
  if(r.missing&&r.missing.length&&!r.ok)h+='<p><b>'+r.missing.length+' items not found in the list.</b> Write their ERP item ID in an "ERP ID" column, or tick "Add items not in the list".</p>'+
   table([{h:'Row',k:'row'},{h:'Item',f:function(x){return (x.name+' '+x.detail).trim()}},{h:'Barcode',k:'barcode'},{h:'Qty',r:1,k:'qty'},{h:'Rate',r:1,k:'rate'}],r.missing);
  if(r.merged&&r.merged.length)h+='<p class="muted">'+r.merged.map(E).join('<br>')+'</p>';
  return h}
 function balOut(r){var h='';
  if(r.ok){h+='<div class="msg k">'+(r.dry_run?'File is fine. Press Import to save. ':'Saved. ')+r.parties+' parties'+(r.bills&&r.bills>r.parties?' ('+r.bills+' bills)':'')+(r.new_parties?' ('+r.new_parties+' new)':'')+', '+r.accounts+' cash / bank accounts.<br>'+
   'Parties owe us (Dr) '+rsx(r.receivable)+' &middot; we owe parties (Cr) '+rsx(r.payable)+' &middot; cash and bank '+rsx(r.cash_bank)+'</div>'}
  h+=errs(r);
  if(r.ok&&r.list&&r.list.length)h+=table([{h:'Row',k:'row'},{h:'Party',k:'party'},{h:'Type',k:'kind'},{h:'Balance',r:1,f:function(x){return fm(x.amount)}},{h:'Dr / Cr',k:'side'},{h:'Bill no',k:'bill_no'},{h:'Bill date',k:'bill_date'},{h:'Credit days',r:1,k:'credit_days'},{h:'Due date',k:'due_date'}],r.list);
  return h}
 function box(id,title,hint,extra){return '<div class="card"><h3>'+title+'</h3><p class="muted">'+hint+'</p><div class="row"><label>File<input id="'+id+'f" type="file" accept=".csv,.xlsx"></label>'+
  extra+'<label>Opening date<input id="'+id+'d" type="date" value="'+today()+'"></label><button class="sec2" id="'+id+'c">Check only</button><button id="'+id+'b" disabled>Import</button></div><div id="'+id+'m"></div></div>'}
 function wire(id,url,args,out){var okFor=null;
  function key(){var f=$(id+'f').files[0];return f?[f.name,f.size,f.lastModified,args(),$(id+'d').value].join('|'):''}
  function run(dry){var f=$(id+'f').files[0];if(!f){msg($(id+'m'),'Choose a file first');return}
   if(!dry&&okFor!==key()){msg($(id+'m'),'Press "Check only" first');return}
   $(id+'b').disabled=true;$(id+'c').disabled=true;$(id+'m').innerHTML='<p class="muted">Working...</p>';
   f.arrayBuffer().then(function(buf){return api('POST',url+'?date='+$(id+'d').value+args()+(dry?'&dry=1':''),null,buf,f.name)}).then(function(r){
    $(id+'m').innerHTML=out(r);okFor=(dry&&r.ok)?key():null;$(id+'b').disabled=!okFor;$(id+'c').disabled=false;if(!dry&&r.ok)sumbox()
   }).catch(function(e){$(id+'c').disabled=false;msg($(id+'m'),e.message)})}
  function reset(){okFor=null;$(id+'b').disabled=true}
  $(id+'c').onclick=function(){run(true)};$(id+'b').onclick=function(){run(false)};
  [id+'f',id+'d',id+'g',id+'n'].forEach(function(x){if($(x))$(x).onchange=reset})}
 function install(){
  if(!window.SCREENS||!SCREENS.import||SCREENS.import._v14c)return false;
  var old=SCREENS.import;
  SCREENS.import=async function(){await old();
   var gs=[];try{gs=await api('GET','/api/godowns')}catch(e){}
   var top='<div class="card"><h3>Opening figures (start of the books)</h3><p class="muted">For items and parties that are already in the list. '+
    'Put them in once: an item or party that already has an opening figure is not given a second one. Use the same opening date for all.</p><div id="opsum" class="muted"></div></div>'+
    box('os','Opening stock - godown count sheet','The stock count sheet: Barcode, Item name, Total qty (or Full packs, Pieces in 1 pack, Loose) and Rate of 1 piece / bag. '+
     'An item is found by its ERP item ID, else its barcode, else its exact name. Value = qty x rate goes to Godown Stock, the other side to Opening Balance Equity.',
     '<label>Godown<select id="osg">'+gs.map(function(g){return '<option value="'+g.id+'">'+E(g.name)+'</option>'}).join('')+'</select></label>'+
     '<label class="chk"><input id="osn" type="checkbox"> Add items not in the list</label>')+
    box('ob','Opening balances - parties, cash and bank','The opening balances workbook. Parties sheet: ERP ID, Party name, Bill no, Bill date, Amount, Dr / Cr, Credit days (or Due date). '+
     'Bill-wise: a party can have one row for each unpaid bill, so the aging is exact (due date = bill date + credit days). '+
     'Dr (or Lena) = the party owes us, Cr (or Dena) = we owe the party. Cash & Bank sheet: Account code, Balance.',
     '<label class="chk"><input id="obn" type="checkbox"> Add parties not in the list</label>');
   var m=$('main'),h2=m.querySelector('h2');
   if(h2)h2.insertAdjacentHTML('afterend',top);else m.insertAdjacentHTML('afterbegin',top);
   wire('os','/api/opening/stock',function(){return '&godown='+($('osg')?$('osg').value:'')+($('osn')&&$('osn').checked?'&new=1':'')},stockOut);
   wire('ob','/api/opening/balances',function(){return $('obn')&&$('obn').checked?'&new=1':''},balOut);
   sumbox()};
  SCREENS.import._v14c=true;return true}
 if(!install()){var n=0,t=setInterval(function(){if(install()||++n>100)clearInterval(t)},100)}
})();
