'use strict'
const $=s=>document.querySelector(s),main=$('main'),esc=s=>String(s??'—').replace(/[&<>"']/g,c=>'&#'+c.charCodeAt(0)+';')
let word,pdf,result,lib,busy=false,tab=0
const officialFiles=[
 {name:'附件2 · 本科毕业论文（设计）格式及装订要求',url:'standards/S1.pdf',candidateClauses:[]},
 {name:'附件4 · 本科毕业论文（设计）格式范文',url:'standards/S2.pdf',candidateClauses:[]},
 {name:'产品设计专业论文注意事项（脱敏文字版）',url:'standards/S3.pdf',candidateClauses:[]},
 {name:'产品设计流程（物联网）',url:'standards/S4.pdf',candidateClauses:[]}
];
const standardState={mode:'bundled',files:[...officialFiles],name:'广西民族师范学院 · 艺术学院 · 产品设计 · 2027届',ruleCount:742,rules:[]}
fetch('/health').then(r=>r.json()).then(data=>{const el=$('#siteVersion');if(el)el.textContent=data.version}).catch(()=>{})
function download(blob,name){const a=document.createElement('a');a.href=URL.createObjectURL(blob);a.download=name;a.click();setTimeout(()=>URL.revokeObjectURL(a.href),30000)}
function reset(){if(busy)return;word=pdf=result=null;tab=0;location.hash='home';route()}
function home(){
 main.replaceChildren($('#start').content.cloneNode(true))
 if(result)main.insertAdjacentHTML('afterbegin','<a href="#report">返回上一份审核报告 →</a>')
 function showStandard(){
  $('#standardName').textContent=standardState.name
  $('#standardCount').textContent=standardState.files.length+' 份'
  $('#ruleCount').textContent=standardState.ruleCount+' 项'
  $('#activeRules').textContent=standardState.ruleCount
  $('#standardList').replaceChildren(...standardState.files.map(f=>{const p=document.createElement('p');if(f.url){const link=document.createElement('a');link.href=f.url;link.target='_blank';link.rel='noopener';link.textContent=f.name+' ↗';p.append(link);p.append(' · 已内置规范')}else{p.textContent=f.name+' · 自定义规则示例 · '+f.candidateClauses.length+' 条候选'}return p}))
  $('#standardStatus').textContent=standardState.mode==='bundled'?'已选择现有标准。可以开始审核。':standardState.rules.length?'已确认 '+standardState.rules.length+' 项页面要求，可以仅对这些项目审核。':standardState.files.length?'已提取候选条款，请对照原文件确认要求。':'请上传格式文件或选择已有标准。'
  $('#scopeText').textContent=standardState.mode==='bundled'?'已加载真实742条规则库；公开演示不运行完整Word后端，未检查规则保持待核。':standardState.rules.length?'仅检查已确认的页面设置，不代表整篇论文符合学校标准。':'新标准需确认后才能执行审核。'
  const clauses=standardState.files.flatMap(file=>file.candidateClauses.map(clause=>({file,clause})))
  $('#ruleEditor').hidden=!clauses.length||standardState.mode==='bundled'
  const choice=$('#clauseChoice');choice.replaceChildren(...clauses.map((entry,i)=>{const option=document.createElement('option');option.value=i;option.textContent=entry.file.name+' 第'+entry.clause.line+'行 · '+entry.clause.text.slice(0,65);return option}))
  $('#confirmedList').replaceChildren(...standardState.rules.map(rule=>{const p=document.createElement('p');p.textContent=rule.property+' = '+rule.expected+' mm · '+rule.source.text.slice(0,80);return p}))
 }
 $('#chooseBundled').onclick=async()=>{
  try{
   const response=await fetch('/api/standards/bundled');if(!response.ok)throw Error('无法读取现有标准')
   const meta=await response.json()
   standardState.mode='bundled';standardState.name=[meta.school,meta.college,meta.major,meta.cohort].filter(Boolean).join(' · ')
   standardState.ruleCount=meta.ruleCount;standardState.files=[...officialFiles];standardState.rules=[];result=null;showStandard();sync()
  }catch(e){$('#error').textContent=e.message}
 }
 $('#clearStandard').onclick=()=>{standardState.mode=null;standardState.name='';standardState.files=[];standardState.rules=[];standardState.ruleCount=0;result=null;showStandard();sync()}
 $('#confirmRule').onclick=()=>{
  const entry=standardState.files.flatMap(file=>file.candidateClauses.map(clause=>({file,clause})))[Number($('#clauseChoice').value)]
  const value=Number($('#expectedMm').value)
  if(!entry||!Number.isFinite(value)||value<=0||value>=1000){$('#error').textContent='请选择来源条款并填写有效的毫米数值。';return}
  const property=$('#propertyChoice').value
  const source={sha256:entry.file.sha256,line:entry.clause.line,text:entry.clause.text}
  if(standardState.rules.some(rule=>rule.property===property&&rule.expected!==value)){$('#error').textContent='同一页面属性出现不同要求，请先确认文件之间的冲突。';return}
  if(standardState.rules.some(rule=>rule.property===property&&rule.expected===value)){$('#error').textContent='该页面要求已经确认。';return}
  const id='CUSTOM-'+(standardState.rules.length+1)
  standardState.rules.push({id,target:'BODY',property,operator:'equals',expected:value,status:'confirmed',source})
  standardState.mode='custom';standardState.name=$('#customName').value.trim();standardState.ruleCount=standardState.rules.length;result=null
  showStandard();sync();$('#error').textContent=''
 }
 const standardInput=$('#standardFiles'),standardDrop=$('#standardDrop')
 standardDrop.onkeydown=e=>{if(['Enter',' '].includes(e.key)){e.preventDefault();standardInput.click()}}
 standardDrop.ondragover=e=>{e.preventDefault();standardDrop.classList.add('over')}
 standardDrop.ondragleave=()=>standardDrop.classList.remove('over')
 standardDrop.ondrop=e=>{e.preventDefault();standardDrop.classList.remove('over');takeStandards(e.dataTransfer.files)}
 standardInput.onchange=()=>{takeStandards(standardInput.files);standardInput.value=''}
 async function takeStandards(files){
  const incoming=Array.from(files);if(!incoming.length)return
  if(standardState.mode==='bundled')standardState.files=[]
  standardState.rules=[];standardState.mode='pending';standardState.name='';standardState.ruleCount=0;result=null;showStandard();sync()
  for(const file of incoming){
   try{
    const reply=await fetch('/api/standards/inspect',{method:'POST',headers:{'X-Local-Audit':'1','X-File-Name':encodeURIComponent(file.name)},body:file})
    const data=await reply.json();if(!reply.ok)throw Error(data.error||'标准文件读取失败')
    if(!standardState.files.some(x=>x.sha256===data.sha256))standardState.files.push(data)
   }catch(e){$('#error').textContent=file.name+' · '+e.message}
  }
  showStandard();sync()
 }
 function sync(){
  const legacy=word&&/\.doc$/i.test(word.name)
  $('#clearWord').hidden=!word;$('#clearWord').disabled=busy
  $('#legacy').hidden=!legacy
  $('#autoLabel').hidden=true;$('#auto').disabled=busy;$('#run').disabled=!['bundled','custom'].includes(standardState.mode)||!word||busy||!!legacy&&!$('#trusted').checked;$('#run').textContent=busy?'正在核对，请稍候…':'开始审核　→'
  $('#wn').textContent=word?.name||'点击载入合成论文（不上传）'
  $('#ws').textContent=word?'预置合成数据 · 点击切换':'公开演示不读取任何真实论文'
  $('#pn').textContent=pdf?pdf.name+' · '+(pdf.size/1048576).toFixed(1)+' MB':'添加同版 PDF';$('#remove').hidden=!pdf
 }
 function take(files){
  if(busy)return
  $('#error').textContent=''
  const incoming=Array.from(files)
  if(incoming.filter(f=>/\.docx?$/i.test(f.name)).length>1||incoming.filter(f=>/\.pdf$/i.test(f.name)).length>1){$('#error').textContent='单篇审核一次只接收一篇。多篇请点上方“批量审核”。';return}
  for(let f of incoming){
   if(/\.docx?$/i.test(f.name)){$('#trusted').checked=false;result=null;if(word&&f!==word&&!Array.from(files).some(x=>/\.pdf$/i.test(x.name)))pdf=null;word=f}
   else if(/\.pdf$/i.test(f.name)){result=null;pdf=f}
   else $('#error').textContent='请选择 DOCX 和可选的 PDF。旧版 DOC 请在 Word 中另存为 DOCX。'
  }sync()
 }
 for(let s of ['#word','#pdf']){
  const el=$(s);el.onchange=()=>{take(el.files);el.value=''}
  el.parentElement.onkeydown=e=>{if(['Enter',' '].includes(e.key)){e.preventDefault();el.click()}}
 }
 const drop=$('#drop')
 drop.ondragover=e=>{e.preventDefault();drop.classList.add('over')}
 drop.ondragleave=()=>drop.classList.remove('over')
 drop.ondrop=e=>{e.preventDefault();drop.classList.remove('over');take(e.dataTransfer.files)}
 $('#remove').onclick=()=>{if(!busy){pdf=result=null;sync()}}
 $('#clearWord').onclick=()=>{if(!busy){word=pdf=result=null;sync()}}
 $('#trusted').onchange=sync
 $('#run').onclick=async()=>{
  if(busy)return
  busy=true;sync();$('#error').textContent=''
  try{
   if(/\.doc$/i.test(word.name)){
    if(!$('#trusted').checked)throw Error('请确认 DOC 来源。')
    $('#run').textContent='Word 正在转换临时副本…'
    const res=await fetch('/convert',{method:'POST',headers:{'X-Local-Audit':1,'X-Trusted-Doc':1,'X-Word-Size':word.size},body:word})
    if(!res.ok)throw Error((await res.json()).error)
    word=new File([await res.blob()],word.name.slice(0,-4)+'_转换.docx')
    if($('#run'))sync()
   }
   if(standardState.mode==='bundled'&&!pdf&&$('#auto')?.checked){
    $('#run').textContent='Word 正在排版…'
    pdf=await renderPdf(word)
    if($('#run'))sync()
   }
   result=standardState.mode==='custom'?await requestCustom():await (await request()).json();result.checkedAt=new Date().toISOString();tab=0;location.hash='report';route()}
  catch(e){if($('#error'))$('#error').textContent=e.message}
  finally{busy=false;if($('#run'))sync();if($('#batchList'))batchView()}
 }

 // Public version: preserve the real UI but replace private-file entry with fixed synthetic input.
 const demoSample=()=>new File(['SYNTHETIC ONLY'],'合成论文.docx',{type:'application/octet-stream'})
 const sampleStandard=()=>new File(['SYNTHETIC ONLY'],'合成标准.docx',{type:'application/octet-stream'})
 const fakeLoad=async e=>{e?.preventDefault();await takeStandards([sampleStandard()]);if($('#ruleEditor')&&!$('#ruleEditor').hidden){$('#expectedMm').value=210;$('#propertyChoice').value='page.widthMm'}}
 const fakeTake=e=>{e?.preventDefault();take([demoSample()]);$('#ws').textContent='两个合成分节：上边距30、35 mm'}
 standardInput.type='button';$('#word').type='button';$('#pdf').type='button'
 const chooseOfficial=e=>{e?.preventDefault();$('#chooseBundled').click()};standardDrop.onclick=chooseOfficial;standardDrop.ondrop=chooseOfficial;standardDrop.onkeydown=e=>{if(['Enter',' '].includes(e.key))chooseOfficial(e)}
 drop.onclick=fakeTake;drop.ondrop=fakeTake;drop.onkeydown=e=>{if(['Enter',' '].includes(e.key))fakeTake(e)}
 $('#pdfpick').onclick=e=>{e.preventDefault();$('#error').textContent='公开演示不读取个人PDF；完整PDF排版核对在本地版运行。'}
 $('#pdfpick').onkeydown=e=>{e.preventDefault()}
 $('#clauseChoice').onchange=()=>{const v=Number($('#clauseChoice').value);const p=['page.widthMm','page.heightMm','page.marginTopMm','page.marginBottomMm'][v];if(p){$('#propertyChoice').value=p;$('#expectedMm').value=[210,297,30,25][v]}}
 const b=$('#chooseBundled');b.textContent='选择已有产品设计标准（742项）';const custom=document.createElement('button');custom.id='customDemo';custom.textContent='体验自定义规则';custom.onclick=fakeLoad;b.after(custom)
 const banner=document.createElement('p');banner.className='fine';banner.textContent='公开静态交互演示：保留校样 V2.0 真实页面结构与742项规则；仅模拟流程及合成数据。核心Word/PDF后端仍在本机，不读取真实文件。'
 main.insertBefore(banner,main.firstChild)
 showStandard();sync()

}
async function requestCustom(){
 const pack={schema:'xiaoyang-rules-1',identity:{standard:standardState.name},rules:standardState.rules}
 const bytes=new TextEncoder().encode(JSON.stringify(pack));let binary='';for(const b of bytes)binary+=String.fromCharCode(b)
 const response=await fetch('/api/audits/custom',{method:'POST',headers:{'X-Local-Audit':'1','X-Rule-Package':btoa(binary)},body:word})
 const data=await response.json();if(!response.ok)throw Error(data.error||'自定义审核失败');return data
}
async function renderPdf(file){
 const r=await fetch('/render',{method:'POST',headers:{'X-Local-Audit':'1','X-Word-Size':file.size},body:file})
 if(!r.ok)throw Error((await r.json()).error)
 return new File([await r.blob()],file.name.slice(0,-5)+'_排版.pdf',{type:'application/pdf'})
}
async function request(selected,source=word,view=pdf){
 const word=source,pdf=view
 if(word.size+(pdf?.size||0)>157286400)throw Error('文件合计超过 150 MB，请先压缩图片。')
 const headers={'X-Local-Audit':'1','X-Word-Size':word.size}
 if(selected)Object.assign(headers,{'X-Options':selected.join(','),'X-Original':result.inputs['.docx'],'X-PDF':result.inputs['.pdf']||''})
 const res=await fetch(selected?'/repair':'/audit',{method:'POST',headers,body:new Blob(pdf?[word,pdf]:[word])})
 if(!res.ok)throw Error((await res.json()).error||'请求失败')
 return res
}
function table(labels,rows){return '<div class="scroll"><table><thead><tr>'+labels.map(x=>'<th>'+esc(x)+'</th>').join('')+'</tr></thead><tbody>'+rows.map(r=>'<tr>'+r.map(c=>'<td>'+esc(c)+'</td>').join('')+'</tr>').join('')+'</tbody></table></div>'}
function list(rows,audit){
 const host=$('#panel')
 host.innerHTML='<div class="bar"><input id="q" type="search" placeholder="搜索编号、要求或关键词" aria-label="搜索规则"><select id="section" aria-label="规则分类">'+Object.entries({'':'全部类别',F:'基础格式',A:'全部前置页',A01:'封面标题',A02:'封面信息',A03:'封面日期',A05:'中文摘要',A08:'英文摘要',A10:'目录标题',A11:'目录条目',F04:'页眉',F05:'页码',C03:'表题',C07:'图题',B:'正文',C:'图表',D:'文献与文末',P:'专业与流程',E:'归档'}).map(([k,v])=>'<option value="'+k+'">'+v+'</option>').join('')+'</select>'+(audit?'<select id="filter" aria-label="审核状态"><option value="">全部状态</option><option>不通过</option><option>通过</option><option>待核</option><option>不适用</option><option>有人工记录</option><option>需要老师确认</option><option>待处理</option><option>已处理</option><option>未记录待核项</option></select>':'')+'</div><p id="total"></p><div id="rules"></div><div class="bar"><button id="prev">上一页</button><span id="page"></span><button id="next">下一页</button></div>'
 let page=0
 function update(){
  let hits=rows.filter(r=>r.id.startsWith($('#section').value)&&(!audit||!$('#filter').value||r.status===$('#filter').value||result?.notes?.[r.id]?.status===$('#filter').value||($('#filter').value==='有人工记录'&&result.notes?.[r.id])||($('#filter').value==='未记录待核项'&&r.status==='待核'&&!result.notes?.[r.id]))&&[r.id,r.criterion,r.scope].join(' ').toLowerCase().includes($('#q').value.trim().toLowerCase()))
  $('#total').textContent='共 '+hits.length+' 项 · 展开查看适用范围及原文依据'
  $('#rules').innerHTML=hits.slice(page*30,page*30+30).map(r=>'<details><summary><small>'+esc(r.id)+'</small><b>'+esc(r.criterion)+'</b><span class="pill '+(r.status==='不通过'?'warn':r.status==='通过'?'ok':'')+'">'+esc(r.status||r.level)+'</span></summary><p>'+esc(r.scope)+'　'+esc(r.method||'')+'</p>'+(r.evidence?'<pre>'+esc(JSON.stringify(r.evidence,null,2))+'</pre>':'')+'<small>'+esc(r.source.join(' · '))+'</small><pre>'+esc(r.basis)+'</pre>'+(audit?noteEditor(r):'')+'</details>').join('')
  if(audit)connectNotes()
  $('#prev').disabled=!page;$('#next').disabled=(page+1)*30>=hits.length;$('#page').textContent=(page+1)+' / '+Math.max(1,Math.ceil(hits.length/30))
 }
 for(let el of host.querySelectorAll('input,select'))el.oninput=()=>{page=0;update()}
 $('#prev').onclick=()=>{page--;update();host.scrollIntoView()}
 $('#next').onclick=()=>{page++;update();host.scrollIntoView()}
 update()
}
function report(){
 let a=result,c=a.counts
 main.innerHTML='<div class="bar"><a id="new" href="#home">← 重新审核</a><button class="right" id="export">下载完整 JSON</button><button id="print">打印当前页</button></div><h1>'+esc(word.name)+'</h1><p>'+esc(pdf?.name||'仅审核 DOCX · 添加同版 PDF 后可核对分页')+'</p><div class="stats">'+['复核提示','不通过','通过','待核','不适用'].map(k=>'<div class="card '+(k==='不通过'?'warn':'')+'">'+k+'<strong>'+(k==='复核提示'?a.alerts.length:c[k]||0)+'</strong></div>').join('')+'</div><div class="tabs">'+['优先复核','目录与页码','全部 742 项','修订副本','段落格式'].map((s,i)=>'<button data-tab="'+i+'" class="'+(tab===i?'active':'')+'">'+s+'</button>').join('')+'</div><section class="card pad" id="panel"></section>'
 if(word.name.endsWith('_转换.docx'))$('#print').before(Object.assign(document.createElement('button'),{textContent:'保存转换稿',id:'converted',onclick:()=>download(word,word.name)}))
 if(queue.length)$('#new').after(Object.assign(document.createElement('a'),{href:'#batch',textContent:'返回批量列表'}))
 if(pdf){
   const savePdf=document.createElement('button');savePdf.textContent='查看 PDF';savePdf.onclick=()=>{let url=URL.createObjectURL(pdf);window.open(url,'_blank','noopener');setTimeout(()=>URL.revokeObjectURL(url),90000)}
   $('#print').before(savePdf,Object.assign(document.createElement('button'),{textContent:'保存 PDF',onclick:()=>download(pdf,pdf.name)}))
  }
 $('#print').before(Object.assign(document.createElement('button'),{id:'offline',textContent:'下载阅读版',onclick:()=>exportReport(false)}),Object.assign(document.createElement('button'),{id:'shortReport',textContent:'下载同学版',onclick:()=>exportReport(true)}))
 $('#new').onclick=reset;$('#print').onclick=()=>print()
 $('#export').onclick=()=>download(new Blob([JSON.stringify(a,null,2)],{type:'application/json'}),word.name.slice(0,-5)+'_审核.json')
 for(const el of main.querySelectorAll('[data-tab]'))el.onclick=()=>{tab=+el.dataset.tab;report()}
 let h=$('#panel')
 if(tab===0){
  h.innerHTML=(a.pairing?'<small>版本初筛 · 对照 '+a.pairing.checked+' 个长段落，'+(a.pairing.compatible?'未发现明显错配。仍需确认两份文件来自同一次排版。':'文字未能完整对应，暂停分页核对。')+'</small>':'')+'<h2>优先复核 · '+a.alerts.length+' 条提示</h2><p>以下提示包含辅助判断。通过仅限已识别范围，段落格式可查看样式继承和异常位置。</p>'+a.alerts.map(x=>'<div class="row"><b>'+esc(x.title)+'</b>　<span class="pill">'+esc(x.where)+'</span><p>'+esc(x.why)+'</p></div>').join('')+(a.options.length?'<button class="primary" id="fix">查看可选修改 →</button>':'')
  if($('#fix'))$('#fix').onclick=()=>{tab=3;report()}
 }else if(tab===1){
  h.innerHTML=!a.footers.length?'<p>请提供同版 PDF 并确保正文起始页可识别。</p>':'<h2>目录核对 · '+a.toc.length+' 条</h2><p>缓存为 Word 内部记录，导出为 PDF 目录显示值。跳转列使用 PDF 物理页。仅缓存不同的条目无需改动正确的显示页码。</p>'+table(['标题','缓存','导出','正文','跳转','结果'],a.toc.map(x=>[x.title,x.cache,x.visible,x.actual,x.link,x.status]))+'<h2>页码位置</h2><p>按左右边距 30 / 25 毫米计算版心。正值向右，负值向左。提示阈值 4 磅为工程设置。</p>'+table(['物理页','预期页码','实际页码','偏移（毫米）'],a.footers.map(x=>[x.page,x.expected,x.number,x.mm]))
  if(a.running)h.insertAdjacentHTML('beforeend','<h2>逐页页眉与页脚</h2><p>页眉按正文逻辑页区分奇偶。偏移量及字号单位为磅。PDF 字体名与 Word 声明可能不同，请结合预览确认。</p>'+table(['物理页','页眉文字','偏移','字体','字号','页码字体','字号'],a.running.map(x=>[x.page,x.header,x.offset,x.font,x.size,x.footer_font,x.footer_size])))
  if(a.running)addPreview(h,a,pdf)
 }else if(tab===2){
  list(a.items,true)
  h.insertAdjacentHTML('afterbegin','<div class="bar"><b id="reviewed"></b><button id="import">恢复记录</button><input hidden id="resume" type="file" accept=".json"></div><p class="fine">展开条目填写判断和备注，保存后下载完整 JSON 留存。恢复时需选用相同的 Word 和 PDF。人工记录与自动结果分开。</p><p id="notice" role="status"></p>')
  refreshCount()
  $('#import').onclick=()=>$('#resume').click()
  $('#resume').onchange=e=>{loadNotes(e.target.files[0]);e.target.value=''}
 }
 else if(tab===4){
  const groups={A01:'封面标题检查点',A03:'封面日期检查点',A04:'中文题名与署名检查点',A07:'英文题名与署名检查点',A05:'中文摘要标题',A08:'英文摘要标题',A10:'目录标题',B02:'章标题',B03:'节标题',B04:'条标题',B06:'正文长段',C03:'中英文表题',C07:'中英文图题'}
  const recs=Object.entries(a.styles).sort((x,y)=>y[1].failed-x[1].failed||y[1].unknown-x[1].unknown)
  h.innerHTML='<h2>识别出的段落</h2><p>'+Object.entries(a.groups).map(([k,n])=>groups[k]+' '+n).join('　')+'</p><p>核对封面日期栏和已识别的主文档段落。封面表格仅提示，不自动修改。正文长段按至少 25 字初筛。字体按文字、字符样式、段落样式及默认值查找，主题字体等保留待核。次数按属性检查点计。</p>'+recs.map(([k,v])=>'<details><summary><small>'+k+'</small><b>'+esc(a.items.find(x=>x.id===k).criterion)+'</b><span class="pill '+(v.failed?'warn':'')+'">'+v.paragraphs+' 段 · '+v.failed+' 异常 · '+v.unknown+' 待核</span></summary>'+table(['段落','文本位置','实测','预期','来源'],v.examples.map(e=>[e.paragraph,e.sample||e.text,e.actual,e.expected,e.origin]))+'</details>').join('')
 }
 else{
  h.innerHTML='<h2>选择要写入副本的修改</h2><p>下载后用 Word 重新导出同版 PDF，再次核对分页、图表和目录。</p>'+a.options.map(([k,l,n])=>'<label class="choice"><input type="checkbox" value="'+k+'">'+(k==='abstract'?'【文字修改】':k==='dot'||k==='style_B04-02'?'【序号标点】':'【格式修改】')+esc(l)+'　'+n+(k==='footer'?' 个页脚部件':' 处')+'</label>').join('')+'<p id="selectedCount">已选 0 项</p><p id="error" role="status"></p>'+(a.options.length?'<button class="primary" id="save" disabled>下载修订副本</button> <button id="validate">用 Word 复验副本</button>':'<p>当前没有适合自动修改的项目。</p>')
  if($('#validate'))$('#validate').onclick=async e=>{
   if(!chosen().length){$('#error').textContent='请先勾选要修改的项目。';return}
   const target=e.target,status=$('#error'),original=word,old=result,prior=pdf,opts=chosen()
   target.disabled=true;h.querySelectorAll('input').forEach(c=>c.disabled=true)
   try{
    const rev=new File([await (await request(opts)).blob()],original.name.slice(0,-5)+'_修订版.docx')
    status.textContent='正在用本机 Word 导出修订版…'
    const view=await renderPdf(rev)
    const response=await fetch('/audit',{method:'POST',headers:{'X-Local-Audit':'1','X-Word-Size':rev.size},body:new Blob([rev,view])})
    const post=await response.json();post.checkedAt=new Date().toISOString()
    if(!response.ok)throw Error(post.error)
    if(result!==old||!target.isConnected)return
    post.applied=old.options.filter(x=>opts.includes(x[0])).map(x=>({action:x[0],description:x[1],count:x[2]}))
    status.textContent='复验完成，请确认以下差异。'
    const box=document.createElement('div')
    box.innerHTML=table(['对比项目','原稿','修订后'],['alerts','footers','toc'].map((k,i)=>[['优先复核提示','已识别正文页','目录条目'][i],old[k].length,post[k].length]).concat([['偏移页数',...[old,post].map(r=>r.footers.filter(x=>Math.abs(x.mm)>1.411).length)],['目录错页或跳转错误',...[old,post].map(r=>r.toc.filter(x=>x.status.endsWith('不符')).length)]]))+'<p>原版和修订版的分页需结合两份 PDF 确认。</p><div class="bar"><button id="getRev">下载复验稿</button><button id="getPdf">下载复验 PDF</button><button id="switch">打开复验报告</button></div>'
    h.append(box)
    if(prior&&old.pairing?.compatible)await showDiff(box,prior,view,opts)
    else box.insertAdjacentHTML('beforeend','<p>本次原稿未附可匹配的 PDF，无法逐页对照。</p>')
    box.querySelector('#getRev').onclick=()=>download(rev,rev.name)
    box.querySelector('#getPdf').onclick=()=>download(view,view.name)
    box.querySelector('#switch').onclick=()=>{word=rev;pdf=view;result=post;tab=0;report()}
    h.querySelectorAll("input").forEach(c=>c.disabled=true);target.hidden=true
   }catch(err){status.textContent=err.message;h.querySelectorAll('input').forEach(c=>c.disabled=false)}finally{target.disabled=false}
  }
  const chosen=()=>[...h.querySelectorAll('input:checked')].map(e=>e.value)
  h.onchange=()=>{$('#selectedCount').textContent='已选 '+chosen().length+' 项';$('#save').disabled=!chosen().length;$('#validate').disabled=!chosen().length}
  if($('#save'))$('#save').onclick=async e=>{
   const btn=e.target,status=$('#error'),name=word.name
   btn.disabled=true;status.textContent='正在核对副本结构…'
   try{const res=await request(chosen());download(await res.blob(),name.slice(0,-5)+'_修订版.docx');status.textContent='已生成独立副本，请在 Word 中复核。'}
   catch(err){status.textContent=err.message}finally{btn.disabled=false}
  }
 }
}
async function route(){
 const hash=location.hash||'#home'
 for(let a of document.querySelectorAll('nav a'))a.classList.toggle('current',a.hash===hash)
 if(hash==='#library'){
  main.innerHTML='<h1>规则库</h1><p>学校格式及装订要求、格式范文、专业通知与设计流程。范文和待核项需结合导师要求判断。</p><section class="card pad" id="panel">正在读取…</section>'
  lib=lib||await (await fetch('/rules')).json()
  if(location.hash===hash){list(lib,false);main.insertAdjacentHTML('afterbegin','<p class="bar"><a href="standards/S1.pdf" target="_blank">附件2 格式及装订要求</a> <a href="standards/S2.pdf" target="_blank">附件4 官方范文</a> <a href="standards/S3.pdf" target="_blank">产品设计注意事项（脱敏文字版）</a> <a href="standards/S4.pdf" target="_blank">产品设计流程</a></p>')}
 }else if(hash==='#batch'){
  if(standardState.mode==='bundled')batchView()
  else main.innerHTML='<h1>批量审核</h1><section class="card pad"><p>请先在首页选择已支持的标准。新上传的官方文件需要完成规则确认与检测能力匹配。</p><a href="#home">返回首页选择标准 →</a></section>'
 }else if(hash==='#help'){
  main.innerHTML='<h1>使用说明</h1><section class="card pad"><h2>准备同一版本的文件</h2><p>旧版 DOC 可单篇只读转换。仅处理可信来源，含宏、嵌入对象、外部域等旧稿请用 Word 自行检查后另存 DOCX，再导出保留目录链接的 PDF。两份文件合计不超过 150 MB。标题一致仍可能存在版本差异。</p><h2>阅读结果</h2><p>核对项共 742 条，包含人工和条件检查。展开可查看原文来源。仅缓存不同表示 Word 内部旧值与实际显示不同。若目录标题重复或 PDF 无文本层，请人工核对。</p><h2>生成修订副本</h2><p>逐项勾选后下载新稿。当前支持限定场景下的目录句点、独立页码段落缩进、保证书日期数字字体、摘要重复措辞，以及普通段落的字体、缩进、行距、标题及图表题注格式。复杂文档需人工处理。建议用同一台电脑重新导出 PDF 比较。</p><h2>文件与隐私</h2><p>本地服务仅监听回环地址。公开静态演示不读取、上传或处理个人文档，演示结果仅为合成数据。</p></section>'
 }else if(hash==='#report'&&result?.kind==='custom-page-audit'){
  const rows=result.findings.map(x=>'<tr><td>'+esc(x.ruleId)+'</td><td>'+esc(x.section)+'</td><td>'+esc(x.property)+'</td><td>'+esc(x.actualMm??'待核')+'</td><td>'+esc(x.expectedMm)+'</td><td>'+esc(x.status)+'</td></tr>').join('')
  main.innerHTML='<h1>页面设置审核</h1><p>'+esc(result.scope)+'</p><section class="card pad"><p>标准版本指纹 '+esc(result.packageHash)+'</p><p>论文指纹 '+esc(result.inputHash)+'</p><div class="scroll"><table><thead><tr><th>规则</th><th>分节</th><th>属性</th><th>实际 mm</th><th>要求 mm</th><th>结果</th></tr></thead><tbody>'+rows+'</tbody></table></div><p>规则来源可在首页已确认列表查看。当前不提供自定义标准自动修复。</p></section><p><a href="#home">返回首页 →</a></p>'
 }else if(hash==='#report'&&result)report()
 else home()
}
const queue=[]
window.onhashchange=route;route()
async function showDiff(host,before,after,options){
 const container=document.createElement('section')
 host.append(container)
 container.innerHTML='<p>正在逐页对照版面…</p>'
 try{
 const response=await fetch('/compare',{method:'POST',headers:{'X-Local-Audit':1,'X-Word-Size':before.size,'X-Options':options.join(',')},body:new Blob([before,after])})
 const diff=await response.json()
 if(!response.ok)throw Error(diff.error)
 container.innerHTML='<h2>逐页对照 · '+diff.before+' → '+diff.after+' 页</h2><p>'+diff.changes.length+' 页有可见变化。比较文字、图像位置和链接目标，以下为变化区域预览。</p>'+diff.review.map(x=>'<p class="warn">'+esc(x)+'</p>').join('')+'<div class="bar" id="pages"></div><div class="twins"></div>'
 const panel=container.querySelector('.twins')
 let counter=0
 async function open(change,button){
  const version=++counter
  container.querySelectorAll('#pages button').forEach(el=>el.classList.toggle('active',el===button))
  panel.innerHTML='<p>正在读取第 '+change.page+' 页…</p>'
  const imgs=await Promise.all([before,after].map(async f=>{
   const res=await fetch('/preview',{method:'POST',headers:{'X-Local-Audit':1,'X-Word-Size':f.size,'X-Index':change.page,'X-Rect':JSON.stringify(change.rect)},body:f})
   if(!res.ok)throw Error('无法显示该页。')
   return await res.blob()
  }))
  if(version!==counter)return
  panel.replaceChildren()
  imgs.forEach((blob,i)=>{
   const fig=document.createElement('figure'),img=new Image()
   fig.textContent=i?'修改后':'修改前'
   img.src=URL.createObjectURL(blob);img.onload=()=>URL.revokeObjectURL(img.src)
   img.alt=fig.textContent+' 第 '+change.page+' 页'
   fig.append(img);panel.append(fig)
  })
 }
 for(const change of diff.changes){
  const btn=document.createElement('button')
  btn.textContent=change.page+' · '+(change.review.length?'待核':change.expected.join('、'))
  btn.onclick=()=>open(change,btn).catch(e=>panel.textContent=e.message)
  container.querySelector('#pages').append(btn)
 }
 container.querySelector('#pages button')?.click()
 }catch(e){container.textContent='对比未完成。'+e.message}
}

const choices=['未复核','待处理','已处理','已确认','需修改','需要老师确认','不适用']
function noteEditor(r){
 const item=result.notes?.[r.id]
 return '<div class="note" data-rule="'+esc(r.id)+'"><select aria-label="人工复核状态">'+choices.map(x=>'<option '+(x===item?.status?'selected':'')+'>'+x+'</option>').join('')+'</select><input maxlength="400" placeholder="记录人工核对依据" aria-label="备注" value="'+esc(item?.memo||'')+'"><button>保存记录</button></div>'
}
function connectNotes(){
 for(const bar of document.querySelectorAll('.note')){
  const id=bar.dataset.rule,button=bar.querySelector('button'),memo=bar.querySelector('input'),select=bar.querySelector('select')
  memo.oninput=select.onchange=()=>button.textContent='保存记录'
  button.onclick=()=>{
   result.notes??={}
   if(!select.selectedIndex&&!memo.value.trim())delete result.notes[id]
   else result.notes[id]={status:select.value,memo:memo.value.trim()}
   button.textContent='已记录'
   refreshCount()
  }
 }
}
function refreshCount(){
 $('#reviewed').textContent='人工记录 '+Object.keys(result.notes||{}).length+' 项'
}
async function loadNotes(file){
 if(!file)return
 const status=$('#notice'),current=result
 try{
  if(file.size>16777216)throw Error('记录文件过大')
  const data=JSON.parse(await file.text())
  if(current!==result)return
  if(data.version!==current.version||data.rule_hash!==current.rule_hash||data.inputs?.['.docx']!==current.inputs['.docx']||data.inputs?.['.pdf']!==current.inputs['.pdf'])throw Error('记录对应的文档、PDF 或规则版本不同。请选回原 DOCX 和同一份 PDF。')
  const notes={}
  for(const [id,r] of Object.entries(data.notes||{})){
   if(!current.items.some(k=>k.id===id)||!choices.includes(r.status)||typeof r.memo!=='string'||r.memo.length>400)throw Error('记录内容不符合要求')
   notes[id]={status:r.status,memo:r.memo}
  }
  if(!Object.keys(notes).length)throw Error('该报告没有人工记录')
  current.notes={...notes,...current.notes};report()
  $('#notice').textContent='人工记录已合并，保留本次已填写的内容。'
 }catch(e){status.textContent=e instanceof SyntaxError?'请导入本站的完整 JSON 报告。':e.message}
}
function exportReport(short){
 const a=result,notes=a.notes||{}
 const summary=['不通过','待核','通过','不适用'].map(k=>k+' '+(a.counts[k]||0)).join('　')
 const body='<h1>毕业论文格式审核</h1><p>'+esc(word.name)+'　'+esc(pdf?.name||'未附 PDF')+'</p><h2>'+summary+'</h2><p>汇总保留自动检查原始判断，人工记录单列。通过限于程序已识别的内容。待核项请结合原文逐项判断。</p>'+
 '<h2>优先复核</h2>'+table(['项目','位置','说明'],a.alerts.map(x=>[x.title,x.where,x.why]))+
 '<h2>人工记录</h2>'+table(['编号','要求','判断','备注'],a.items.filter(x=>notes[x.id]).map(x=>[x.id,x.criterion,notes[x.id].status,notes[x.id].memo]))+
 '<h2>可选修改</h2>'+table(['内容','数量'],a.options.map(x=>[x[1],x[2]]))+
 '<h2>目录核对</h2>'+table(['标题','缓存','导出','正文','跳转','结论'],a.toc.map(x=>[x.title,x.cache,x.visible,x.actual,x.link,x.status]))+
 '<h2>版心与页码</h2>'+table(['PDF 页','应显示','实测','偏移 mm'],a.footers.map(x=>[x.page,x.expected,x.number,x.mm]))+
 '<h2>全部核对项</h2><p>点击编号可展开依据。打印时默认只打印展开内容。</p>'+a.items.map(x=>'<details><summary>'+esc(x.id)+'　'+esc(x.status)+'　'+esc(x.criterion)+'</summary><p>'+esc(x.method)+' · '+esc(x.source.join(' / '))+'</p><pre>'+esc(x.basis)+'</pre><pre>'+esc(JSON.stringify(x.evidence,null,2))+'</pre></details>').join('')+
 '<h2>复核信息</h2><pre>'+esc(JSON.stringify({version:a.version,inputs:a.inputs,rule_hash:a.rule_hash,pairing:a.pairing},null,2))+'</pre>'
 const header='<!doctype html><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><title>论文审核报告</title><style>body{max-width:960px;margin:5% auto;padding:0 16px;overflow-wrap:anywhere;color:#203c33;font:15px/1.65 system-ui}td,th,details{border-bottom:1px solid #d7e1de;text-align:left;padding:9px}table{width:100%;border-collapse:collapse}th{background:#edf6f2}h2{margin-top:32px}pre{white-space:pre-wrap}summary{cursor:pointer}tr{break-inside:avoid}.scroll{overflow:auto}summary::marker{color:#218668}</style>'
 const brief='<h1>论文审核摘要</h1><p>'+esc(word.name)+'</p><p>'+summary+'</p><h2>需要本人检查</h2>'+table(['项目','位置'],a.alerts.map(x=>[x.title,x.where]))+'<h2>本次修订</h2>'+(a.applied?'<p>已用本机 Word 排版并重新审核。</p>'+table(['已执行的修改','修改数量'],a.applied.map(x=>[x.description,x.count])):'<p>本报告记录当前稿件的审核结果，尚无本次修改及复验记录。</p>')
 const time='<p>审核时间 '+esc(a.checkedAt?new Date(a.checkedAt).toLocaleString():'未记录')+'　版本 '+esc(a.version)+'</p>'
 download(new Blob([header,short?brief:body,time],{type:'text/html;charset=utf-8'}),word.name.slice(0,-5)+(short?'_审核摘要.html':'_审核报告.html'))
}

let batchStop=false,batchAuto=false
function batchView(){
 main.innerHTML='<h1>批量审核</h1><p>公开演示批量流程：仅载入两份预置合成数据，不读取任何实际文件；完整批量审核需本地服务。</p><section class="card pad"><div class="bar"><button id="add" class="primary">添加文件</button><input id="many" type="file" accept=".docx,.pdf" hidden multiple><button id="go">审核待处理文件</button><button id="stop" hidden>完成当前篇后暂停</button><button id="brief">下载汇总</button><button id="clear">清空列表</button></div><label class="choice"><input id="bulkWord" type="checkbox">缺少 PDF 时用本机 Word 排版，仅用于可信文件</label><p id="batchMsg" role="status"></p><div id="batchList"></div></section><p>最多 12 篇，每对不超过 150 MB。已审核的结果留在本页内存中，刷新前请下载单篇记录。</p>'
 const go=$('#go'),add=$('#add'),clear=$('#clear'),picker=$('#many'),auto=$('#bulkWord'),stop=$('#stop'),msg=$('#batchMsg')
 auto.checked=batchAuto;auto.onchange=()=>batchAuto=auto.checked
 stop.onclick=()=>{batchStop=true;stop.textContent='本篇完成后暂停'}
 picker.disabled=true;auto.checked=false;auto.disabled=true;add.textContent='载入两份合成论文';add.onclick=()=>{for(let i=1;i<=2;i++){const id='synthetic-'+i;if(!queue.some(x=>x.id===id)){queue.push({id,name:'合成论文 '+i,docx:new File(['SYNTHETIC ONLY'],'合成论文-'+i+'.docx')})}}paint()}
 picker.onchange=()=>{
  let errors=[]
  for(let f of picker.files){
   const m=f.name.match(/^(.+)\.(docx|pdf)$/i)
   if(!m||f.name.startsWith('~$')){errors.push(f.name+' 格式不支持');continue}
   const id=m[1].toLowerCase(),ext=m[2].toLowerCase()
   let item=queue.find(x=>x.id===id)
   if(!item){
    if(queue.length>=12){errors.push('已满 12 篇');break}
    item={id,name:m[1]};queue.push(item)
   }
   if(item[ext]||item.report){errors.push('请先移除同名条目 '+f.name);continue}
   item[ext]=f;item.error=null
  }
  picker.value='';msg.textContent=errors.join('　');paint()
 }
 clear.onclick=()=>{
  if(!confirm('清空批量列表及未下载的记录？'))return
  if(queue.some(x=>x.report===result))result=word=pdf=null
  queue.length=0;paint()
 }
 $('#brief').onclick=()=>{
  const rows=queue.map(x=>{
   const a=x.report
   return [x.name,a?'完成':x.error||'待审核',a?.alerts.length,a?.counts['不通过']||0,a?.counts['待核'],a?.footers.length||'未识别',a?.toc.filter(t=>t.status.endsWith('不符')).length,a?.options.length,Object.keys(a?.notes||{}).length]
  })
  const doc='<!doctype html><meta charset="utf-8"><title>批量审核汇总</title><style>body{margin:5%;font:15px/1.6 system-ui;color:#164f42}td,th{padding:12px;text-align:left;border-bottom:1px solid #ddd}</style><h1>批量审核汇总</h1><p>仅统计已完成的单篇检查。未识别分页时需人工核对目录和页码。</p>'+table(['文件','状态','复核提示','不通过','待核','正文页','目录错页或跳转','可选修改','人工记录'],rows)
  download(new Blob([doc],{type:'text/html;charset=utf-8'}),'论文审核汇总.html')
 }
 function paint(){
  if(!go.isConnected)return
  go.disabled=busy||!queue.some(x=>x.docx&&!x.report)
  stop.hidden=!busy||!queue.some(x=>x.running)
  clear.disabled=busy||!queue.length
  auto.disabled=add.disabled=busy
  $('#brief').disabled=!queue.some(x=>x.report)
  $('#batchList').innerHTML='<h2>已完成 '+queue.filter(x=>x.report).length+' / '+queue.length+'</h2>'+queue.map((x,i)=>'<div class="row"><div class="bar"><b>'+esc(x.name)+'</b><small>'+(x.pdf?'附 PDF':'无 PDF')+'</small><span class="pill '+(x.error?'warn':x.report?'ok':'')+'">'+esc(x.running||x.error||(x.report?x.report.alerts.length+' 条提示 · '+(x.report.counts['待核']||0)+' 项待核':x.docx?'待处理':'缺少 DOCX'))+'</span>'+(x.report?'<button data-open="'+i+'">查看报告</button>':'')+'<button data-remove="'+i+'" '+(busy?'disabled':'')+'>移除</button></div></div>').join('')
  for(let btn of main.querySelectorAll('[data-open]'))btn.onclick=()=>{
   const x=queue[+btn.dataset.open];word=x.docx;pdf=x.pdf;result=x.report;tab=0;location.hash='report'
  }
  for(let btn of main.querySelectorAll('[data-remove]'))btn.onclick=()=>{
   const x=queue[+btn.dataset.remove]
   if(x.report&&!confirm('移除本篇及其未下载的记录？'))return
   if(x.report&&x.report===result)result=word=pdf=null
   queue.splice(+btn.dataset.remove,1);paint()
  }
 }
 go.onclick=async()=>{
  if(busy)return
  busy=true;batchStop=false;msg.textContent=''
  const refresh=()=>{if(go.isConnected)paint();else if($('#batchList'))batchView()}
  try{
   for(const item of queue){
    if(batchStop)break
    if(item.report||!item.docx)continue
    item.error=null
    try{
     if(batchAuto&&!item.pdf){item.running='Word 排版中';refresh();item.pdf=await renderPdf(item.docx)}
     item.running='审核中';refresh()
     item.report=await (await request(null,item.docx,item.pdf||null)).json();item.report.checkedAt=new Date().toISOString()
    }catch(e){item.error=e.message}finally{item.running=''}
   }
  }finally{busy=false;refresh();if($('#run'))home()}
 }
 paint()
}

function addPreview(host,a,file){
 const viewer=document.createElement('dialog')
 viewer.innerHTML='<div class="bar"><button id="backPage">上一页</button><b id="where"></b><input type="number" id="gotoPage" min="1" aria-label="目标物理页"><button id="jump">跳页</button><button id="zoom">放大</button><button id="nextPage">下一页</button><button class="right" id="closePage">关闭</button></div><p id="previewText"></p><img alt="PDF 页面预览">'
 host.append(viewer)
 const img=viewer.querySelector('img'),desc=viewer.querySelector('#previewText')
 let current=1,version=0,url
 const last=a.running.at(-1).page
 function clean(){if(url)URL.revokeObjectURL(url);url=null;img.removeAttribute('src')}
 async function show(i){
  if(!Number.isInteger(i)||i<1||i>last)return
  clean()
  const thisVersion=++version
  current=i;viewer.querySelector('#gotoPage').value=i
  if(!viewer.open)viewer.showModal()
  viewer.querySelector('#backPage').disabled=i<=1;viewer.querySelector('#nextPage').disabled=i>=last
  viewer.querySelector('#where').textContent='PDF 第 '+i+' 页'
  desc.textContent='正在读取…'
  const row=a.footers.find(x=>x.page===i)
  try{
   const r=await fetch('/preview',{method:'POST',headers:{'X-Local-Audit':'1','X-Word-Size':file.size,'X-Index':i},body:file})
   if(!r.ok)throw Error('无法显示该页，请打开原 PDF 查看。')
   const image=await r.blob()
   if(thisVersion!==version||!viewer.open)return
   url=URL.createObjectURL(image);img.src=url
   desc.textContent=row?'正文页码 '+(row.number??'待核')+'　偏移 '+(row.mm??'待核')+' mm':'正文之前'
  }catch(e){if(thisVersion===version)desc.textContent=e.message}
 }
 viewer.querySelector('#gotoPage').max=last
 viewer.querySelector('#jump').onclick=()=>show(Number(viewer.querySelector('#gotoPage').value))
 viewer.querySelector('#zoom').onclick=e=>{const big=viewer.classList.toggle('largePreview');e.target.textContent=big?'适应页面':'放大'}
 viewer.onclose=()=>{++version;clean()}
 viewer.querySelector('#closePage').onclick=()=>viewer.close()
 viewer.querySelector('#backPage').onclick=()=>show(current-1)
 viewer.querySelector('#nextPage').onclick=()=>show(current+1)
 for(const [index,table] of [...host.querySelectorAll('table')].entries()){
  for(const [j,row] of [...table.tBodies[0].rows].entries()){
   const info=index===0?a.toc[j]:null
   const page=index===0?(info?.actual?info.actual+a.running[0].page-1:null):Number(row.cells[0].textContent)
   if(!page||page>last)continue
   const cell=row.cells[0],btn=document.createElement('button')
   btn.className='pageLink';btn.textContent=cell.textContent;btn.title='预览物理页 '+page
   btn.onclick=()=>show(page);cell.replaceChildren(btn)
  }
 }
 host.insertAdjacentHTML('afterbegin','<p class="fine">点击目录标题或物理页码，可以直接查看对应的 PDF 正文页。</p>')
}

