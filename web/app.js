"use strict";
const $ = (s) => document.querySelector(s);
const esc = (v) => String(v ?? "").replace(/[&<>"\x27]/g, c => ({"&":"&amp;","<":"&lt;",">":"&gt;","\"":"&quot;","\x27":"&#39;"}[c]));
let config, extractionCapabilities=null, page="sources", currentTask, currentSource;
let capabilityCategories=[];
let libraryPlan=null;
let toastTimer;
let extractionTimer=null;
let activeUpload=null;
let activeBatch=null;
let savingLink=false;
const selectedSources=new Set();
function creationKey(){return globalThis.crypto?.randomUUID?.()||`group-${Date.now()}-${Math.random().toString(36).slice(2)}`;}
const fileAccept=".txt,.md,.docx,.pdf,.png,.jpg,.jpeg,.webp,.gif,.bmp,.tif,.tiff,.mp3,.wav,.m4a,.flac,.aac,.mp4,.mov,.webm,.avi,.mkv,.srt,.vtt";
const labels={READY:"可蒸馏",WAITING_INPUT:"待补充证据",WAITING_RESULT:"待 Codex 蒸馏",WAITING_REVIEW:"待人工审核",APPROVED:"已批准 · 待导出",EXPORTED:"已导出",FAILED:"处理失败",REJECTED:"已退回",CREATED:"已创建"};
function tag(status){return `<span class="tag ${["WAITING_INPUT","WAITING_REVIEW","FAILED"].includes(status)?"warn":""}">${esc(labels[status]||status)}</span>`;}
function toast(message,error=false){clearTimeout(toastTimer);$("#toast").textContent=message;$("#toast").className=error?"error":"";$("#toast").hidden=false;toastTimer=setTimeout(()=>$("#toast").hidden=true,6000);}
async function api(path,body){const r=await fetch(path,{method:body===undefined?"GET":"POST",headers:body===undefined?{}:{"Content-Type":"application/json","X-CSRF-Token":config.csrf},body:body===undefined?undefined:JSON.stringify(body)});const data=await r.json();if(!r.ok)throw Error(data.error||"操作失败");return data;}
async function uploadApi(path,body,signal){const r=await fetch(path,{method:"POST",headers:{"Content-Type":"application/json","X-CSRF-Token":config.csrf},body:JSON.stringify(body),signal});const data=await r.json();if(!r.ok)throw Error(data.error||"上传失败");return data;}
async function busy(button,fn){button.disabled=true;try{await fn();}catch(e){toast(e.message,true);const error=$("#form-error");if(error)error.textContent=e.message;}finally{button.disabled=false;}}
function modal(title,body){stopExtractionPoll();$("#modal-title").textContent=title;$("#modal-body").innerHTML=body;$("#modal").showModal();}
function closeModal(){if(savingLink){toast("正在收录链接，请稍候");return;}if(activeUpload||activeBatch){toast("上传中，请先等待完成或点击取消上传",true);return;}$("#modal").close();}
$("#modal").addEventListener("close",scheduleExtractionPoll);
$("#modal").addEventListener("cancel",e=>{if(savingLink){e.preventDefault();return;}if(activeUpload||activeBatch){e.preventDefault();toast("上传中，请先等待完成或点击取消上传",true);}});
$("#close-modal").onclick=closeModal;
$("#modal").addEventListener("click",e=>{if(e.target===$("#modal")){const r=$("#modal").getBoundingClientRect();if(e.clientX<r.left||e.clientX>r.right||e.clientY<r.top||e.clientY>r.bottom)closeModal();}});
function desktopExitReason(){
    if(savingLink||activeUpload||activeBatch)return "有资料正在导入，退出可能导致文件夹没有合并为任务。";
    const edited=$("#modal").open && [...document.querySelectorAll("#modal textarea, #modal input")].some(field=>
        (field.type==="file" && field.files?.length) ||
        (["text","textarea","url"].includes(field.type) && field.value!==field.defaultValue));
    if(edited||[...studioDrafts.values()].some(hasStudioInput)||[...questionsByCategory.values()].some(Boolean))
        return "还有未提交的内容，退出后这些草稿会丢失。";
    return "";
}
function openImportFromPage(){
    if(page==="knowledge"||page==="project"){
        showImport("file",{studio:page});
    }else if(page==="enterprise"&&$("#enterprise-category")){
        showImport("folder",{category:$("#enterprise-category").value,purpose:$("#enterprise-purpose").value.trim()});
    }else if(libraryPlan)showImport("folder",libraryPlan);
    else showImport();
}
$("#import-button").onclick=openImportFromPage;
window.addEventListener("hashchange",()=>{
    if(!config||$("#modal").open)return;
    const route=window.location.hash.slice(1);
    if(route==="link")showImport("link",page==="sources"?libraryPlan:null);
    else if(["project","knowledge","enterprise","tasks","community","guide","assets"].includes(route))navigate(route);
});
$("#modal").addEventListener("close",()=>{
    if(window.location?.hash==="#link"){
        window.history.replaceState(null,"",page==="sources"?window.location.pathname+window.location.search:"#"+page);
    }
});
document.querySelectorAll("[data-nav]").forEach(b=>b.onclick=()=>navigate(b.dataset.nav));
window.addEventListener("beforeunload",e=>{if(savingLink||activeUpload||activeBatch){e.preventDefault();e.returnValue="";}});
function title(main,sub){$("#page-title").textContent=main;$("#page-subtitle").textContent=sub;}
function categoryById(id){return capabilityCategories.find(item=>item.id===id);}
function categoryTitle(id){
    const item=categoryById(id);
    return item?`${item.level_label} · ${item.name}`:id;
}
function categoryOptions(allowGeneral){
    const levels=new Map();
    for(const item of capabilityCategories){
        if(!levels.has(item.level_label))levels.set(item.level_label,[]);
        levels.get(item.level_label).push(item);
    }
    const general=allowGeneral?'<option value="">通用知识蒸馏</option>':"";
    return general+[...levels].map(([label,items])=>`<optgroup label="${esc(label)}">${items.map(item=>`<option value="${esc(item.id)}">${esc(item.name)}</option>`).join("")}</optgroup>`).join("");
}
function categoryControls(prefix,allowGeneral=true){
    if(!capabilityCategories.length)return "";
    return `<div class="capability-fields"><label for="${prefix}-category">${allowGeneral?"任务类型":"能力类别"}</label><select id="${prefix}-category">${categoryOptions(allowGeneral)}</select><div id="${prefix}-guidance" class="capability-guidance" aria-live="polite"></div></div>`;
}
function matrixHtml(matrix){
    if(!matrix)return "";
    const rows=Object.entries(matrix).map(([label,value])=>`<div><dt>${esc(label)}</dt><dd>${esc(value)}</dd></div>`).join("");
    return `<details class="capability-matrix"><summary>查看完整任务卡</summary><dl class="capability-facts">${rows}</dl></details>`;
}
function categoryGuidance(item,withMatrix){
    if(!item)return "";
    return `<p class="capability-method">${esc(item.level_label)} · ${esc(item.method_label)}蒸馏</p><dl class="capability-facts">${[["适用岗位",item.roles],["准备资料",item.inputs],["目标产物",item.output],["验证方式",item.validation]].map(([label,value])=>`<div><dt>${label}</dt><dd>${esc(value)}</dd></div>`).join("")}</dl>${withMatrix?matrixHtml(item.matrix):""}`;
}
function bindCategory(prefix,purposeSelector,preset){
    const select=$("#"+prefix+"-category");
    if(!select||!capabilityCategories.length)return;
    const purpose=$(purposeSelector),initialPurpose=purpose.value;
    let previousSuggestion=initialPurpose;
    if(preset?.category&&categoryById(preset.category))select.value=preset.category;
    function update(){
        const item=categoryById(select.value);
        const suggestion=item?.example||initialPurpose;
        if(!purpose.value.trim()||purpose.value===previousSuggestion)purpose.value=suggestion;
        previousSuggestion=suggestion;
        $("#"+prefix+"-guidance").innerHTML=categoryGuidance(item,prefix==="enterprise");
    }
    update();
    if(preset?.purpose)purpose.value=preset.purpose;
    select.onchange=update;
}
function selectedCategory(){return $("#task-category")?.value||"";}
function categoryParam(id){return id?{capability_category:id}:{};}
async function loadCategories(){
    const catalog=await api("/api/capabilities");
    if(!Array.isArray(catalog.categories)||!catalog.categories.length)throw Error("企业能力目录尚未就绪");
    capabilityCategories=catalog.categories;
}
let navigationId=0;
async function navigate(next,plan=null){
    if(activeUpload||activeBatch){toast("上传中，请先等待完成或点击取消上传",true);return;}
    stopExtractionPoll();
    clearTimeout(toastTimer);$("#toast").hidden=true;
    const visit=++navigationId;
    if($("#modal").open)closeModal();
    $("#content").innerHTML='<p class="quiet" role="status">正在读取…</p>';
    if(window.history)window.history.replaceState(null,"",next==="sources"?window.location.pathname+window.location.search:"#"+next);
    page=next;
    if(document.body)document.body.dataset.page=page;
    libraryPlan=next==="sources"?plan:null;
    currentTask=null;currentSource=null;
    document.querySelectorAll("[data-nav]").forEach(b=>b.classList.toggle("selected",b.dataset.nav===next));
    try{
        if(next==="sources"){
            title("资料库","勾选资料，即可分类、加入合集或合并蒸馏。");
            const result=await api("/api/library");
            if(visit!==navigationId)return;
            enterLibrary(result,libraryPlan);
        }else if(next==="knowledge"||next==="project"){
            if(next==="knowledge")title("知识蒸馏","把读过、看过、听过的资料整理成能复用的方法。");
            else title("项目蒸馏","从需求和参考资料中提炼项目方案、实施任务与验收标准。");
            await renderStudio(next,plan);
        }else if(next==="enterprise"){
            title("企业能力蒸馏","从一个业务问题开始，把团队经验整理成可验证的方法。");
            await renderEnterprise();
        }else if(next==="tasks"){
            title("蒸馏任务","保留证据，提炼方法，再验证效果。");
            const result=await api("/api/task-library");
            if(visit!==navigationId)return;
            enterLibrary(result);
        }else if(next==="community"){
            title("模板与 Skill","按资料和目标选模板。");
            const examples=await api("/api/community");
            if(visit===navigationId)renderCommunity(examples);
        }else if(next==="assets"){
            title("能力资产库","检索能力，回看依据，跟踪每次试用的结果。");
            await renderAssets();
        }else{
            title("使用指南","从第一份资料开始，积累可复用的能力。");renderGuide();
        }
    }catch(e){
        if(visit===navigationId)$("#content").innerHTML=`<div class="notice warn">${esc(e.message)}。请重新打开工作台或刷新页面。</div>`;
    }
}
function showCombinedTask(chosen,groupName=""){
    if(!chosen.length)return;
    modal("合并为一个蒸馏任务",`<p>已选 ${chosen.length} 份资料，原件与各自的来源证据保留。</p><ul class="folder-list">${chosen.map(s=>`<li>${esc(s.title)}</li>`).join("")}</ul><label for="combined-title">任务名称</label><input id="combined-title" maxlength="200" value="${esc(libraryPlan?.title||groupName||categoryById(libraryPlan?.category)?.name||(chosen.length===1?chosen[0].title:"资料合集"))}">${categoryControls("task")}<label for="purpose">蒸馏用途</label><textarea id="purpose">综合这些资料，提炼相互关联的方法，形成可执行的 SOP、Skill 与 Agent 候选规范。</textarea><p class="hint">尚未完成文字提取的资料会进入等待状态，全部具备证据后才能生成任务包。</p><div id="form-error" class="error-text"></div><div class="form-footer"><button class="primary" id="save-task">创建一个合并任务</button></div>`);
    bindCategory("task","#purpose",libraryPlan);
    const key=creationKey();
    $("#save-task").onclick=e=>busy(e.target,async()=>{const task=await api("/api/tasks",{source_ids:chosen.map(s=>s.id),title:$("#combined-title").value,purpose:$("#purpose").value,creation_key:key,...categoryParam(selectedCategory())});closeModal();await navigate("tasks");await openTask(task.id);});
}
const importModes={file:"选择文件",folder:"选择文件夹",text:"粘贴文本",link:"粘贴链接"};
function showImport(initialMode="file",preset=null){
    if(savingLink||activeUpload||activeBatch){toast("正在导入，请稍候",true);return;}
    const tabs=Object.entries(importModes).map(([mode,name])=>`<button id="${mode}-tab">${name}</button>`).join("");
    modal("导入资料",`<div class="tabs import-tabs">${tabs}</div><div id="import-form"></div>`);
    for(const mode of Object.keys(importModes))$("#"+mode+"-tab").onclick=()=>importForm(mode,preset);
    importForm(initialMode,preset);
}
function importForm(mode,preset=null){
    if(savingLink||activeUpload||activeBatch){toast("正在导入，不能切换导入方式",true);return;}
    for(const name of Object.keys(importModes))$("#"+name+"-tab").classList.toggle("active",mode===name);
    if(mode==="folder")return folderForm(preset);
    if(mode==="link")return linkForm(preset);
    $("#import-form").innerHTML=mode==="file"?`<div class="galaxy-file-upload"><label for="file">选择本地资料</label><input type="file" id="file" accept="${fileAccept}"></div><p class="hint">单文件上限 ${esc(formatBytes(config.max_file_bytes||20*1024*1024*1024))}。大文件会分块上传到本机。TXT、Markdown、DOCX、文本型 PDF 可提取文字。图片和音视频会保留原件，并尝试用本机自动 OCR/ASR 提取文字证据；识别结果仍需核对。视频抽帧 OCR 只覆盖抽取帧文字，不代表完整画面理解。</p><div id="upload-progress" class="upload-progress" hidden><div class="upload-bar"><span></span></div><p id="upload-text">准备上传…</p></div><div id="form-error" class="error-text"></div><div class="form-footer"><button id="cancel-upload" hidden>取消上传</button><button class="primary" id="submit-import">导入并检查</button></div>`:`<label for="text-title">资料名称</label><input id="text-title" placeholder="例如：课程笔记 · 客户访谈方法" maxlength="200"><label for="raw-text">原始文本</label><textarea id="raw-text" rows="8" placeholder="粘贴资料原文，或已有转写。保留页码、时间和说话人更方便追溯。"></textarea><div id="form-error" class="error-text"></div><div class="form-footer"><button class="primary" id="submit-import">收录文本</button></div>`;$("#submit-import").onclick=e=>busy(e.target,async()=>{let r;if(mode==="file"){const f=$("#file").files[0];if(!f)throw Error("请先选择资料文件");r=await uploadFile(f,e.target);}else{r=await api("/api/import/text",{title:$("#text-title").value,text:$("#raw-text").value});}closeModal();toast(r.restored_from_trash?"已从回收站还原，原分类和合集已恢复":"资料已收录，相同内容会复用已有来源");if(preset?.studio)return studioImported(preset.studio,[r]);await navigate("sources",preset);await openSource(r.id);});if($("#cancel-upload"))$("#cancel-upload").onclick=()=>cancelActiveUpload();}
function folderEntries(files){
    const supported=new Set(fileAccept.split(","));
    const max=Number(config.max_file_bytes)||20*1024**3;
    return Array.from(files).map(file=>{
        const path=file.webkitRelativePath||file.name;
        const suffix="."+file.name.split(".").pop().toLowerCase();
        const reason=path.split("/").some(p=>p.startsWith(".")||p==="__MACOSX")?"隐藏或系统文件":!supported.has(suffix)?"不支持的格式":!file.size?"空文件":file.size>max?"超过单文件上限":"";
        return {file,path,status:reason?"skipped":"pending",detail:reason};
    });
}
function renderFolderEntries(entries){
    const count=status=>entries.filter(e=>e.status===status).length;
    const ready=entries.filter(e=>e.status!=="skipped");
    $("#folder-summary").textContent=`共 ${entries.length} 个文件 · 可导入 ${ready.length} 个 / ${formatBytes(ready.reduce((n,e)=>n+e.file.size,0))} · 已收录 ${count("success")} · 失败 ${count("failed")} · 跳过 ${count("skipped")} · 已取消 ${count("cancelled")}`;
    const names={pending:"待导入",uploading:"导入中",success:"已收录",failed:"失败",skipped:"跳过",cancelled:"已取消"};
    $("#folder-list").innerHTML=entries.map(e=>`<li><span class="folder-path">${esc(e.path)}</span><small>${esc(formatBytes(e.file.size))} · ${names[e.status]}${e.detail?" · "+esc(e.detail):""}</small></li>`).join("");
}
function lockFolderPlan(locked){
    for(const id of ["task-category","folder-purpose"]){
        const control=$("#"+id);
        if(control)control.disabled=locked;
    }
}
function folderForm(preset=null){
    $("#import-form").innerHTML=`<label for="folder">选择本地文件夹</label><input type="file" id="folder" webkitdirectory multiple><p class="hint">包含子文件夹，按顺序逐个导入后合为一个蒸馏任务。隐藏文件、不支持格式、空文件和超过 ${esc(formatBytes(config.max_file_bytes||20*1024**3))} 的文件会跳过。相同内容复用已有来源；文件夹内原件分别保留，任务统一引用各份资料的证据。</p>${categoryControls("task")}<label for="folder-purpose">这一组资料要解决什么问题？</label><textarea id="folder-purpose">综合文件夹内的资料，提炼关联方法，形成可执行的 SOP、Skill 与 Agent 候选规范。</textarea><p id="folder-summary" role="status">请选择文件夹</p><ul id="folder-list" class="folder-list"></ul><div id="upload-progress" class="upload-progress" hidden><div class="upload-bar"><span></span></div><p id="upload-text"></p></div><div id="form-error" class="error-text"></div><div class="form-footer"><button id="cancel-upload" hidden>停止导入</button><button id="retry-folder-task" hidden>重试创建合并任务</button><button id="folder-task" class="primary" hidden>打开合并蒸馏任务</button><button id="folder-done" hidden>返回资料库</button><button id="submit-import" class="primary" disabled>导入文件夹</button></div>`;
    if(preset?.studio){
        $(".import-tabs + #import-form .hint").textContent="包含子文件夹。收录后会把成功导入的资料一起选入当前任务，保留每份来源。";
        $("#import-form .capability-fields")?.remove();
        $('label[for="folder-purpose"]').hidden=true;
        $("#folder-purpose").hidden=true;
    }else bindCategory("task","#folder-purpose",preset);
    let entries=[];
    $("#folder").onchange=e=>{if(activeBatch)return;lockFolderPlan(false);entries=folderEntries(e.target.files);renderFolderEntries(entries);$("#submit-import").hidden=false;$("#upload-progress").hidden=true;$("#form-error").textContent="";$("#submit-import").disabled=!entries.some(e=>e.status==="pending");$("#folder-done").hidden=true;$("#folder-task").hidden=true;$("#retry-folder-task").hidden=true;};
    $("#cancel-upload").onclick=cancelActiveUpload;
    $("#folder-done").onclick=async()=>{
        closeModal();
        if(preset?.studio){
            const ids=[...new Set(entries.filter(item=>item.status==="success").map(item=>item.sourceId))];
            if(ids.length)await studioImported(preset.studio,ids.map(id=>({id})));
            return;
        }
        await navigate("sources");
        if(!entries.task||page!=="sources"||!$("#task-filter"))return;
        libraryView.task=String(entries.task.id);
        libraryView.more=true;
        for(const entry of entries){
            if(entry.status==="success"&&itemIndex.has(entry.sourceId)&&!itemIndex.get(entry.sourceId).trashed_at)
                selectedSources.add(String(entry.sourceId));
        }
        renderLibrary();
    };
    const showOutcome=()=>{
        lockFolderPlan(true);
        $("#submit-import").hidden=true;
        $("#folder-done").hidden=false;
        $("#folder-done").textContent=preset?.studio?(entries.some(item=>item.status==="success")?"选用已收录资料":"返回任务设置"):entries.task?"整理本批资料":"返回资料库";
        $("#folder-task").hidden=!entries.task;
        $("#retry-folder-task").hidden=!entries.taskError;
        $("#form-error").textContent=entries.taskError||"";
    };
    $("#folder-task").onclick=async()=>{closeModal();await navigate("tasks");await openTask(entries.task.id);};
    $("#retry-folder-task").onclick=e=>busy(e.target,async()=>{
        if(activeBatch||activeUpload)return;
        activeBatch={cancelled:false};
        const controls=["file-tab","folder-tab","text-tab","link-tab","folder","task-category","folder-purpose","folder-done"];
        controls.forEach(id=>$("#"+id)?.setAttribute("disabled","disabled"));
        try{await createFolderTask(entries);showOutcome();setUploadStatus(entries.task?"合并蒸馏任务已创建，可打开查看":entries.taskError);}
        finally{activeBatch=null;controls.forEach(id=>$("#"+id)?.removeAttribute("disabled"));lockFolderPlan(true);}
    });
    $("#submit-import").onclick=e=>busy(e.target,async()=>{await uploadFolder(entries,$("#folder-purpose").value,selectedCategory(),!preset?.studio);showOutcome();
        if(preset?.studio){
            $("#folder-done").classList.add("primary");
            const count=entries.filter(item=>item.status==="success").length;
            setUploadStatus(count?`已收录 ${count} 份。请选用后在当前页面创建任务。`:"没有成功收录的资料，请检查文件。");
        }});
}
async function createFolderTask(entries){
    const ids=[...new Set(entries.filter(e=>e.status==="success").map(e=>e.sourceId))];
    if(!ids.length||entries.task)return;
    try{entries.task=await api("/api/tasks",{source_ids:ids,title:entries.taskTitle,purpose:entries.taskPurpose,creation_key:entries.creationKey,...categoryParam(entries.capabilityCategory)});entries.taskError="";}
    catch(error){entries.taskError=`资料已保留，但合并任务创建失败：${error.message}。可重试创建，无需重新上传。`;}
}
async function uploadFolder(entries,purpose="综合文件夹内的资料，提炼关联方法，形成可执行的 SOP、Skill 与 Agent 候选规范。",capabilityCategory="",autoCreate=true){
    if(activeBatch||activeUpload)throw Error("已有导入任务正在进行");
    const batch={cancelled:false};activeBatch=batch;
    entries.capabilityCategory=capabilityCategory;
    entries.taskPurpose=purpose.trim()||"综合这些资料，形成可执行的 SOP、Skill 与 Agent 候选规范。";
    entries.taskTitle=entries[0]?.path.includes("/")?entries[0].path.split("/")[0]:"资料合集";
    entries.creationKey=creationKey();
    for(const id of ["file-tab","folder-tab","text-tab","link-tab","folder","task-category","folder-purpose","submit-import"])$("#"+id)?.setAttribute("disabled","disabled");
    $("#cancel-upload").hidden=false;
    try{
        for(const entry of entries){
            if(entry.status!=="pending")continue;
            if(batch.cancelled){entry.status="cancelled";continue;}
            entry.status="uploading";renderFolderEntries(entries);
            try{
                const result=await uploadFile(entry.file);
                entry.sourceId=result.id;entry.status="success";
                entry.detail=(result.restored_from_trash?"已从回收站还原 · ":"")+"来源 ID "+result.id;
            }
            catch(error){entry.status=batch.cancelled?"cancelled":"failed";entry.detail=error.message;}
            renderFolderEntries(entries);
        }
        const incomplete=entries.some(e=>["failed","cancelled"].includes(e.status));
        if(incomplete)entries.taskTitle+="（部分导入）";
        if(autoCreate){
            setUploadStatus("资料收录结束，正在创建一个合并蒸馏任务…");
            $("#cancel-upload").disabled=true;
            await createFolderTask(entries);
        }
    }finally{
        activeBatch=null;
        for(const id of ["file-tab","folder-tab","text-tab","link-tab","folder","task-category","folder-purpose"])$("#"+id)?.removeAttribute("disabled");
        $("#cancel-upload").hidden=true;$("#cancel-upload").disabled=false;
        renderFolderEntries(entries);if(autoCreate)setUploadStatus(entries.task?`已创建一个合并任务，包含 ${new Set(entries.filter(e=>e.status==="success").map(e=>e.sourceId)).size} 份资料${batch.cancelled?"；导入已停止，仅包含已收录项":""}`:entries.taskError||"没有成功收录的资料，未创建任务");
    }
    return entries;
}
function formatBytes(bytes){const n=Number(bytes)||0;if(n>=1024**3)return (n/1024**3).toFixed(n>=10*1024**3?1:2)+" GiB";if(n>=1024**2)return (n/1024**2).toFixed(n>=10*1024**2?1:2)+" MiB";if(n>=1024)return (n/1024).toFixed(1)+" KiB";return n+" B";}
function uploadChunkSize(){const limit=Number(config.chunk_bytes)||4*1024*1024;return Math.max(1,limit);}
function bytesToBase64(buffer){const bytes=new Uint8Array(buffer);let binary="";for(let i=0;i<bytes.length;i+=0x8000){binary+=String.fromCharCode(...bytes.subarray(i,i+0x8000));}return btoa(binary);}
function setUploadUi(offset,total){const pct=total?Math.min(100,Math.round(offset/total*100)):0;const progress=$("#upload-progress"),bar=$("#upload-progress span"),text=$("#upload-text");if(progress)progress.hidden=false;if(bar)bar.style.width=pct+"%";if(text)text.textContent=`${pct}% · ${formatBytes(offset)} / ${formatBytes(total)}`;}
function setUploadStatus(text){const progress=$("#upload-progress"),label=$("#upload-text");if(progress)progress.hidden=false;if(label)label.textContent=text;}
function cancelActiveUpload(){if(activeBatch){activeBatch.cancelled=true;toast("已停止后续文件；已收录资料会保留");}const upload=activeUpload;if(!upload)return;if(upload.completing){toast("正在校验并保存，请稍候",true);return;}upload.cancelled=true;if(upload.controller)upload.controller.abort();if($("#cancel-upload"))$("#cancel-upload").disabled=true;toast("正在取消上传…");}
async function uploadFile(file,button){
    const max=Number(config.max_file_bytes)||20*1024*1024*1024;
    if(file.size>max)throw Error(`文件超过上限 ${formatBytes(max)}，请拆分后导入`);
    $("#folder-tab")?.setAttribute("disabled","disabled");$("#file-tab")?.setAttribute("disabled","disabled");$("#text-tab")?.setAttribute("disabled","disabled");$("#link-tab")?.setAttribute("disabled","disabled");
    if($("#cancel-upload"))$("#cancel-upload").hidden=false;
    setUploadUi(0,file.size);
    const session={id:null,cancelled:false,controller:null,completing:false};
    activeUpload=session;
    let offset=0;
    try{
        // Let creation return its id so a cancellation can remove the server session.
        const created=await uploadApi("/api/uploads",{name:file.name,size:file.size});
        session.id=created.id;
        if(session.cancelled)throw Error("上传已取消");
        while(offset<file.size){
            if(session.cancelled)throw Error("上传已取消");
            const size=Math.min(uploadChunkSize(),file.size-offset);
            const content=bytesToBase64(await file.slice(offset,offset+size).arrayBuffer());
            if(session.cancelled)throw Error("上传已取消");
            session.controller=new AbortController();
            const result=await uploadApi(`/api/uploads/${encodeURIComponent(session.id)}/chunk`,{offset,content},session.controller.signal);
            if(session.cancelled)throw Error("上传已取消");
            const nextOffset=Number(result.offset);
            if(!Number.isFinite(nextOffset)||nextOffset!==offset+size)throw Error("上传进度异常，请重试");
            offset=nextOffset;setUploadUi(offset,file.size);
        }
        session.completing=true;
        if($("#cancel-upload"))$("#cancel-upload").disabled=!activeBatch;
        setUploadStatus("正在校验并保存…");
        session.controller=new AbortController();
        const source=await uploadApi(`/api/uploads/${encodeURIComponent(session.id)}/complete`,{},session.controller.signal);
        if(session.cancelled)throw Error("上传已取消");
        return source;
    }catch(e){
        const cancelled=e.name==="AbortError"||e.message==="上传已取消"||session.cancelled;
        if(session.id&&!session.completing){try{await uploadApi(`/api/uploads/${encodeURIComponent(session.id)}/cancel`,{});}catch{}}
        throw Error(cancelled?"上传已取消":e.message);
    }finally{
        if(activeUpload===session)activeUpload=null;
        if(!activeBatch){$("#folder-tab")?.removeAttribute("disabled");$("#file-tab")?.removeAttribute("disabled");$("#text-tab")?.removeAttribute("disabled");$("#link-tab")?.removeAttribute("disabled");}
        if($("#cancel-upload")){$("#cancel-upload").hidden=!activeBatch;$("#cancel-upload").disabled=!!activeBatch?.cancelled;}
        if(button&&!activeBatch)button.disabled=false;
    }
}
function stopExtractionPoll(){if(extractionTimer){clearTimeout(extractionTimer);extractionTimer=null;}}
function isMediaSource(s){return (s?.kind||s?.type)==="media";}
function isExtractionActive(job){return job&&["QUEUED","RUNNING"].includes(job.status);}
function scheduleExtractionPoll(){stopExtractionPoll();if(page!=="sources"||!currentSource||$("#modal")?.open)return;extractionTimer=setTimeout(()=>refreshExtraction(currentSource.id,{poll:true}),3000);}
function extractionSummary(){if(!extractionCapabilities)return "在本机提取，识别结果需要核对。";return [["asr","语音转写"],["ocr","图片识字"]].map(([key,label])=>`${label}：${extractionCapabilities[key]?.available?"已就绪":"暂不可用"}`).join("；")+"。资料在本机处理。";}
function warningText(w){if(!w||typeof w!=="object")return String(w??"");const parts=[];if(w.reason)parts.push(w.reason);if(w.from||w.to)parts.push([w.from,w.to].filter(Boolean).join(" → "));return parts.length?parts.join(" · "):JSON.stringify(w);}

function extractionHtml(job,s){
    if(!isMediaSource(s))return "";
    const active=isExtractionActive(job), failed=job?.status==="FAILED", succeeded=job?.status==="SUCCEEDED";
    const statusText=job?({QUEUED:"已排队",RUNNING:"正在提取",SUCCEEDED:"提取成功",FAILED:"提取失败"}[job.status]||job.status):"尚未启动";
    const detail=succeeded?`已写入新的文字证据版本。机器识别，待核对；识别引文可用于创建蒸馏任务，但仍要检查错字、漏字和上下文。`:failed?esc(job.error||"未取得有效文字证据，请检查音轨、画面或补充人工文字。"):active?"系统会在当前详情页每 3 秒查看一次进度；打开弹窗或离开页面会暂停轮询。":"可尝试本机自动 ASR/OCR，也可以继续人工补充文字证据。";
    const meta=job?.result?.engine?`<div class="extract-meta">引擎：${esc(typeof job.result.engine==="string"?job.result.engine:[job.result.engine.name,job.result.engine.model,job.result.engine.version].filter(Boolean).join(" · "))}</div>`:"";
    const coverage=job?.result?.video_frame_ocr?.coverage;
    const times=coverage?.completed_times_seconds||coverage?.sample_times_seconds||[];
    const coverageText=coverage?`<p class="hint">画面文字：成功抽样 ${esc(coverage.frames_sampled??0)} 帧${times.length?`（${esc(times[0])}—${esc(times[times.length-1])} 秒）`:""}${coverage.duration_seconds?`；视频总长 ${esc(Number(coverage.duration_seconds).toFixed(1))} 秒`:""}${coverage.failed_times_seconds?.length?`，另有 ${coverage.failed_times_seconds.length} 帧识别失败`:""}。未抽样的画面尚未检查。</p>`:"";
    const warnings=Array.isArray(job?.result?.warnings)&&job.result.warnings.length?`<ul class="extract-warnings">${job.result.warnings.map(w=>`<li>${esc(warningText(w))}</li>`).join("")}</ul>`:"";
    return `<div class="extract-panel" id="extract-panel"><div><span class="extract-state ${esc((job?.status||"idle").toLowerCase())}">${esc(statusText)}</span><strong>本地自动提取</strong><p>${detail}</p>${meta}${coverageText}${warnings}<p class="hint">${esc(extractionSummary())}</p></div><button id="start-extract" ${active?"disabled":""}>${failed?"重试自动提取":succeeded?"重新提取":active?"提取中":"自动提取文字"}</button></div>`;
}
async function refreshExtraction(id,{poll=false}={}){
    if(page!=="sources"||!currentSource||String(currentSource.id)!==String(id)||$("#modal")?.open)return;
    try{
        const job=await api(`/api/sources/${encodeURIComponent(id)}/extraction`);
        if(page!=="sources"||!currentSource||String(currentSource.id)!==String(id)||$("#modal")?.open)return;
        const panel=$("#extract-panel");
        if(panel){panel.outerHTML=extractionHtml(job,currentSource);bindExtractionControls(currentSource,job);}
        if(job?.status==="SUCCEEDED"&&poll){toast("自动提取完成；机器识别，待核对");await openSource(id);return;}
        if(isExtractionActive(job))scheduleExtractionPoll();
    }catch(e){
        const panel=$("#extract-panel");
        if(panel)panel.outerHTML=`<div class="extract-panel" id="extract-panel"><div><span class="extract-state failed">提取状态不可用</span><strong>本地自动提取</strong><p>${esc(e.message)}</p><p class="hint">可以继续人工补充文字证据。</p></div><button id="start-extract">重试连接</button></div>`;
        if($("#start-extract"))$("#start-extract").onclick=()=>refreshExtraction(id);
    }
}
function bindExtractionControls(s,job){if($("#start-extract"))$("#start-extract").onclick=e=>busy(e.target,async()=>{const started=await api(`/api/sources/${s.id}/extract`,{force:job?.status==="SUCCEEDED"});const panel=$("#extract-panel");if(panel)panel.outerHTML=extractionHtml(started,s);bindExtractionControls(s,started);toast(started.status==="SUCCEEDED"?"已有成功提取结果；机器识别，待核对":"已启动本地自动提取");if(isExtractionActive(started))scheduleExtractionPoll();if(started.status==="SUCCEEDED")await openSource(s.id);});}
async function openSource(id){
    stopExtractionPoll();
    const visit=++navigationId;
    try{
        const [s,job]=await Promise.all([
            api("/api/sources/"+encodeURIComponent(id)),
            api(`/api/sources/${encodeURIComponent(id)}/extraction`).catch(()=>null)
        ]);
        if(visit!==navigationId||page!=="sources")return;
        currentSource=s;
        const segments=s.segments||[], row=itemIndex.get(s.id);
        const meta=row?`<p>${esc(categoryNames.get(row.category_id)||"未分类")} · ${row.task_count} 项任务引用${row.collection_ids.length?" · 合集 "+esc(row.collection_ids.map(id=>collectionNames.get(id)).join("、")):""}</p>`:"";
        const controls=s.trashed_at?`<div class="notice">这份资料在回收站中，原文和历史引用已保留。还原后可以继续使用。</div><div class="actions"><button id="restore-source">还原资料</button><button class="danger" id="purge-source">永久删除</button></div>`:`
            ${s.status==="WAITING_INPUT"?`<div class="notice warn">目前还没有可蒸馏的文字证据。可尝试本机自动 OCR/ASR，或补充人工整理并标注方式。</div>`:`<div class="notice">请核对复杂表格、截图和音视频转写。每个任务会锁定创建时的证据版本。</div>`}
            ${extractionHtml(job,s)}
            <div class="actions">
              ${segments.length||s.links?.length?'<button class="primary" id="create-task">创建蒸馏任务</button>':""}
              <button id="source-project">用于项目蒸馏</button>
              <button id="transcript">补充文字证据</button>
              ${row?'<button id="manage-source">管理资料</button>':""}
            </div>`;
        $("#content").innerHTML=`<button class="back" id="back">← 返回资料库</button>
            <h2 class="detail-title">${esc(s.title)}</h2>
            <div class="detail-meta">${tag(s.status)}　${esc(mediaNames[row?.media_type]||s.kind)} · ${segments.length} 个证据片段
            ${meta}来源 ID　${esc(s.id)}<br>SHA-256　${esc(s.sha256||s.hash||"—")}</div>
            ${s.links?.length?linkOrigins(s.links):""}
            ${controls}<h3 class="section-title">来源证据</h3>
            ${segments.length?segments.map((p,i)=>`<details class="segment" ${i===0?"open":""}><summary>${esc(p.locator||"片段 "+(i+1))} · ${esc(p.id)}</summary><pre>${esc(p.text)}</pre></details>`).join(""):`<p class="quiet">${s.links?.length?"可以先创建任务，提取到文字后再开始蒸馏。":"等待文字证据后，才能创建蒸馏任务。"}</p>`}`;
        $("#back").onclick=e=>busy(e.currentTarget,refreshLibrary);
        if(s.trashed_at){
            $("#restore-source").onclick=()=>restoreItems([s]);
            $("#purge-source").onclick=()=>purgeItems([row||s]);return;
        }
        $("#source-project").onclick=()=>navigate("project",{source_ids:[s.id]});
        $("#transcript").onclick=()=>showTranscript(s);
        if($("#manage-source"))$("#manage-source").onclick=()=>itemMenu(row);
        if($("#create-task"))$("#create-task").onclick=()=>showCreateTask(s);
        bindExtractionControls(s,job);
        if(isExtractionActive(job))scheduleExtractionPoll();
    }catch(e){toast(e.message,true);}
}
function showTranscript(s){modal("补充文字证据",`<p class="hint">新增证据版本，旧任务仍引用原版本。人工摘要不能标为逐字稿。</p><label for="method">文字来源方式</label><select id="method"><option value="manual_transcript">人工核对逐字稿</option><option value="asr_transcript">语音识别转写（需复核）</option><option value="ocr">OCR 识别（需复核）</option><option value="cleaned_summary">人工整理摘要（非逐字稿）</option></select><label for="transcript-text">文字证据</label><textarea id="transcript-text" rows="9" placeholder="建议保留时间段、页码、说话人。"></textarea><div id="form-error" class="error-text"></div><div class="form-footer"><button class="primary" id="save-transcript">保存新证据版本</button></div>`);$("#save-transcript").onclick=e=>busy(e.target,async()=>{await api(`/api/sources/${s.id}/transcript`,{text:$("#transcript-text").value,method:$("#method").value});closeModal();await openSource(s.id);toast("证据已保存");});}
function showCreateTask(s,previewVersion=null){
    const waiting=s.status==="WAITING_INPUT",key=creationKey();
    const pinned=s.versions?.find(v=>v.id===previewVersion);
    const changed=pinned&&pinned.id!==s.versions[s.versions.length-1].id;
    const notice=waiting?"可先创建任务。拿到转写或补充文字后，任务会自动进入待蒸馏状态。":
        changed?`资料库已有相同原文和后续补录。本次将使用刚核对的原文版本 V${pinned.version}。如需使用最新补录，请关闭此窗口后从资料详情创建任务。`:"";
    modal("创建蒸馏任务",`<p class="detail-title-task">${esc(s.title)}</p>
        ${notice?`<div class="notice">${esc(notice)}</div>`:""}
        ${categoryControls("task")}
        <label for="purpose">希望帮助你完成什么实际任务？</label>
        <textarea id="purpose" placeholder="例如，把课程中的客户访谈方法转成销售同事能执行的访谈 SOP，包含提问步骤、判断标准和失败处理。"></textarea>
        <p class="hint">用途越具体，方法越容易落地。本轮通过 Codex 处理任务包，不会自动调用付费 API。</p>
        <div id="form-error" class="error-text"></div>
        <div class="form-footer"><button class="primary" id="save-task">生成任务</button></div>`);
    bindCategory("task","#purpose",libraryPlan);
    $("#save-task").onclick=e=>busy(e.target,async()=>{
        const t=await api("/api/tasks",{
            ...(waiting?{source_ids:[s.id]}:{source_id:s.id}),
            ...(previewVersion?{pinned_version_id:previewVersion}:{}),
            creation_key:key,purpose:$("#purpose").value,...categoryParam(selectedCategory())
        });
        closeModal();
        await navigate("tasks");
        await openTask(t.id);
    });
}
const payloadLabels={
    WHEN:"判断时机",INPUT:"观察信息",IF:"触发条件",THEN:"建议判断",BECAUSE:"判断依据",EXCEPT:"例外条件",EVIDENCE:"原文证据",CONFIDENCE:"可信程度",ESCALATE:"转人工条件",
    concepts:"核心概念",principles:"原理",relations:"概念关联",from:"前置概念",to:"关联概念",relation:"关系",evidence:"证据",applications:"应用与反例",
    trigger:"触发条件",required_inputs:"所需输入",ordered_steps:"执行步骤",actor:"执行岗位",action:"行动",tool:"工具",check:"检查",on_failure:"异常处理",outputs:"交付成果",stop_condition:"停止条件",
    case_background:"案例背景",key_variables:"关键变量",rationale:"当时的原因",observed_outcome:"观察结果",transfer_conditions:"迁移条件",confounders:"偶然因素",
    objective:"决策目标",constraints:"约束",options:"备选方案",option:"方案",tradeoff:"权衡",opportunity_cost:"机会成本",choice:"选择与理由",rejected_reasons:"弃选原因",risks:"风险",actual_result:"实际结果",decision_owner:"决策岗位",
    failure_signature:"异常信号",expected:"预期",actual:"实际情况",suspected_causes:"可能原因",verified_causes:"核实的原因",containment:"止损",repair_steps:"修复步骤",retest:"复测",escalation:"升级条件",
    observed_behaviors:"观察到的行为",customer_statements:"用户原话",hypothesized_motives:"动机假设",alternative_explanations:"其他解释",journey:"决策环节",segment_scope:"样本范围",verification_question:"验证问题",
    example_refs:"样例出处",observable_features:"可观察特征",region:"区域",attribute:"属性",observation:"观察",style_rules:"风格规则",negative_examples:"反例",review_criteria:"质检标准",generation_prompt:"生成提示词",feedback:"反馈"
};
const payloadOrder=Object.keys(payloadLabels);
function payloadHtml(value){
    if(Array.isArray(value))return `<ol class="asset-items">${value.map(item=>`<li>${payloadHtml(item)}</li>`).join("")}</ol>`;
    if(value&&typeof value==="object"){
        if("quote" in value&&"segment_id" in value)return `<blockquote>${esc(value.quote)}<small>来源 ${esc(value.source_id)} · 提取版本 ${esc(value.extraction_version_id)} · <a href="#evidence-${esc(value.segment_id)}" data-evidence="${esc(value.segment_id)}" data-quote="${esc(value.quote)}">片段 ${esc(value.segment_id)}</a></small></blockquote>`;
        return `<dl class="asset-fields">${Object.entries(value).sort(([a],[b])=>payloadOrder.indexOf(a)-payloadOrder.indexOf(b)).map(([name,item])=>`<div><dt>${esc(payloadLabels[name]||name)}</dt><dd>${payloadHtml(item)}</dd></div>`).join("")}</dl>`;
    }
    return esc(value);
}
function capabilityResults(result){
    if(!result.capability_assets)return "";
    return `<h3 class="section-title">企业能力资产 · ${result.capability_assets.length}</h3>${result.capability_assets.map(asset=>`<article class="capability-asset"><h3>${esc(asset.title)}</h3>${payloadHtml(asset.payload)}<h4>适用边界</h4><p>${esc(asset.limitations)}</p><details class="asset-refs"><summary>核对全部来源（${asset.evidence.length} 条）</summary>${payloadHtml(asset.evidence)}</details></article>`).join("")}`;
}
function showEvidence(task,link){
    const id=link.dataset.evidence;
    const segment=task.segments.find(item=>String(item.id)===id);
    if(!segment)return;
    const source=task.sources.find(item=>item.id===segment.source_id);
    const quote=link.dataset.quote||"";
    const at=quote?segment.text.indexOf(quote):-1;
    const context=at<0?esc(segment.text):
        esc(segment.text.slice(0,at))+"<mark>"+esc(quote)+"</mark>"+esc(segment.text.slice(at+quote.length));
    const version=source?.source_version?.version;
    modal("核对原文",`<div class="proof">
        <h3>${esc(segment.source_title||source?.title)}</h3>
        <p class="detail-meta">${esc(segment.locator)} · 片段 ${esc(id)} ${version?"· 文字版本 "+esc(version):""}</p>
        <div class="proof-context" tabindex="0">${context}</div>
        <p class="quiet">${at<0?"请对照任务锁定的原文核实结论。":"高亮显示任务引用的原文。请结合上下文判断结论是否成立。"}</p>
        <div class="form-footer"><button id="proof-close" class="primary">返回结果</button></div>
    </div>`);
    $("#proof-close").onclick=closeModal;
    $(".proof-context mark")?.scrollIntoView({block:"nearest"});
}
function resultHtml(r){if(!r)return "";return `<h3 class="section-title">蒸馏结果</h3><p>${esc(r.summary)}</p>${capabilityResults(r)}<h3 class="section-title">知识卡片 · ${r.cards.length}</h3>${r.cards.map(c=>`<article class="claim"><h3>${esc(c.title)}</h3><span class="tag neutral">${esc({source_claim:"来源观点",inference:"推论 · 待核实",practice:"实践陈述（待核实）"}[c.evidence_type]||c.evidence_type)}</span><p>${esc(c.claim)}</p><blockquote>${esc(c.quote)}<br><small><a class="cite-link" data-evidence="${esc(c.segment_id)}" data-quote="${esc(c.quote)}" href="#evidence-${esc(c.segment_id)}">核对原文 · 片段 ${esc(c.segment_id)} ↗</a></small></blockquote><p><strong>适用：</strong>${esc(c.application)}</p><p><strong>边界：</strong>${esc(c.limits)}</p></article>`).join("")}<h3 class="section-title">SOP · ${esc(r.sop.title)}</h3><p><strong>触发：</strong>${esc(r.sop.trigger)}</p><p><strong>输入：</strong>${esc(Array.isArray(r.sop.inputs)?r.sop.inputs.join("；"):r.sop.inputs)}</p><ol class="steps">${r.sop.steps.map(s=>`<li><strong>${esc(s.action)}</strong><small>执行者：${esc(s.actor)}</small><div>检查：${esc(s.check)}</div><div class="quiet">失败处理：${esc(s.failure)}</div></li>`).join("")}</ol><p><strong>验收：</strong>${esc(Array.isArray(r.sop.acceptance)?r.sop.acceptance.join("；"):r.sop.acceptance)}</p><h3 class="section-title">候选能力</h3><p>Skill：${esc(r.skill.name)} — ${esc(r.skill.description)}</p><p>Agent 规范：${esc(r.agent.name)} — ${esc(r.agent.mission)}</p><div class="notice">这些是候选能力文件。人工审核通过与导出，不代表已经安装 Skill、启动 Agent 或证明实践有效。</div>`;}
function projectBriefHtml(t){
    const fields=[...studioFields,["acceptance","验收场景"]];
    const facts=fields.filter(([key])=>t.project[key]).map(([key,label])=>
        `<div><dt>${label}</dt><dd>${esc(t.project[key])}</dd></div>`);
    const uses=t.project.references.map(ref=>{
        const source=t.sources.find(item=>item.id===ref.source_id);
        return `<div><dt>${esc(source?.title||"参考资料")}</dt><dd>${esc(ref.use)}</dd></div>`;
    });
    const delivery=studioModes.project[t.project_mode];
    return `<div class="project-brief">
        <strong>本轮交付</strong>　${esc(delivery.output)}
        ${facts.length||uses.length?`<details><summary>项目要求与资料用途</summary><dl>${facts.join("")}${uses.join("")}</dl></details>`:""}
        <p>${t.brief_only?"当前只有项目需求，已有功能和运行效果待核实。":""}本任务只生成分析与交付文档，不会修改目标项目或启动实施。</p>
    </div>`;
}
async function openTask(id){stopExtractionPoll();
    const visit=++navigationId;
    try{
        const t=await api("/api/tasks/"+encodeURIComponent(id));
        if(visit!==navigationId)return;
        currentTask=t;
        const result=t.result?.result || null;
        const evidenceSources=(t.sources||[t.source]).filter(Boolean);
        const sourceLabels=evidenceSources.filter(s=>s.status!=="PURGED").map(s=>s.title);
        const archived=evidenceSources.length-sourceLabels.length;
        if(archived)sourceLabels.push(archived+" 份仅保留历史证据");
        $("#content").innerHTML=`<button class="back" id="back">← 返回蒸馏任务</button><h2 class="detail-title">${esc(t.title||t.purpose)}</h2><p>${esc(t.purpose)}</p><div class="detail-meta">${tag(t.status)} <span class="tag">${t.capability_category?"企业能力蒸馏 · ":""}${esc(taskTypeName(t))}</span>　结果版本 ${esc(t.version||0)}<br>任务 ID：${esc(t.id)}<br>资料：${esc(t.source_count||t.source_ids?.length||1)} 份 · ${esc(sourceLabels.join('、')||t.source_title||t.source_id)}</div>${t.project?projectBriefHtml(t):""}${t.capability_category||t.project?enterpriseActions(t):`<div class="actions">${t.status!=="WAITING_INPUT"?`<a class="button-link" href="/api/tasks/${encodeURIComponent(id)}/packet" download>下载 Codex 任务包</a><button id="copy-packet">复制任务包</button>`:""}<button id="refresh-task">刷新任务状态</button>${["WAITING_RESULT","REJECTED"].includes(t.status)?`<button class="primary" id="submit-result">回填蒸馏结果</button>`:""}${t.status==="WAITING_REVIEW"?`<button class="primary" id="review">人工审核</button>`:""}${["APPROVED","EXPORTED"].includes(t.status)?`<button class="primary" id="export">${t.status==="EXPORTED"?"查看导出文件":"导出知识与能力包"}</button><button id="feedback">记录实践反馈</button>`:""}</div>`}${t.status==="WAITING_INPUT"?`<div class="notice warn">正在等待 ${esc(t.pending_source_ids?.length||0)} 份资料的文字证据。全部就绪后统一生成任务包。可打开下方资料检查提取进度或补充证据。</div>`:""}<div class="actions">${(t.sources||[]).filter(s=>s.status!=="PURGED").map(s=>`<button data-task-source="${esc(s.id)}">${esc(s.title)}${(t.pending_source_ids||[]).includes(s.id)?" · 待证据":""}</button>`).join("")}</div>${!t.project&&!t.capability_category&&t.status==="WAITING_RESULT"?`<div class="notice">下一步：下载或复制任务包，交给当前 Codex 对话处理；完成后把 JSON 结果回填到这里。网页不会自动操作 Codex。</div>`:""}${t.project?projectResultHtml(result):resultHtml(result)}
            <h3 class="section-title">本任务锁定的证据</h3>${(t.segments||[]).map(p=>`<details class="segment" id="evidence-${esc(p.id)}"><summary>${esc(p.source_title||p.source_id||"")} · ${esc(p.locator||p.id)}</summary><pre>${esc(p.text)}</pre></details>`).join("")}
            <h3 class="section-title">审核与版本记录</h3>${(t.reviews||[]).map(r=>`<div class="event">V${esc(r.version)} · ${esc(r.created_at.slice(0,10))} · ${r.decision==="approve"?"批准":"退回"} · ${esc(r.note)}</div>`).join("")||"<p class=\"quiet\">尚无人工审核记录。</p>"}
            <h3 class="section-title">${t.capability_category?"任务补充反馈":"实践反馈"}</h3>${(t.feedback||[]).map(f=>`<div class="event">${esc(f.created_at)} · 待验证<br>${esc(f.text)}</div>`).join("")||"<p class=\"quiet\">尚无实践反馈。</p>"}
            <h3 class="section-title">任务轨迹</h3>${(t.events||[]).map(e=>`<div class="event">${esc(e.created_at)} · ${esc(e.step||e.action||e.event||"")} · ${esc(e.status||"")} ${esc(e.step==="export_task"&&e.error?.startsWith(config.data_dir+"/")?e.error.slice(config.data_dir.length+1):e.error||e.detail||"")}</div>`).join("")}`;
        if(t.capability_category||t.project)bindEnterpriseTask(t);
        $("#back").textContent=page==="assets"?"← 返回能力资产库":"← 返回蒸馏任务";
        $("#back").onclick=e=>page==="assets"?navigate("assets"):busy(e.currentTarget,refreshLibrary);
        if(page==="tasks"&&taskMode()&&itemIndex.has(t.id)){
            const manage=document.createElement("button");
            manage.id="manage-task";
            manage.textContent="管理任务";
            manage.onclick=()=>itemMenu(itemIndex.get(t.id));
            $("#back").after(manage);
        }
        $("#refresh-task").onclick=()=>openTask(id);
        document.querySelectorAll("[data-task-source]").forEach(b=>b.onclick=async()=>{await navigate("sources");await openSource(b.dataset.taskSource);});
        document.querySelectorAll("[data-evidence]").forEach(link=>link.onclick=event=>{
            event.preventDefault();
            showEvidence(t,link);
        });
        if($("#copy-packet"))$("#copy-packet").onclick=e=>busy(e.target,async()=>{const r=await fetch(`/api/tasks/${id}/packet`);if(!r.ok)throw Error("任务包读取失败");await navigator.clipboard.writeText(await r.text());toast("任务包已复制，可粘贴到 Codex");});
        if($("#submit-result"))$("#submit-result").onclick=()=>showResult(t);
        if($("#review"))$("#review").onclick=()=>showReview(t);
        if($("#export"))$("#export").onclick=e=>busy(e.target,()=>exportTask(t));
        if($("#feedback"))$("#feedback").onclick=()=>showFeedback(t);
    }catch(e){toast(e.message,true);}
}

function showReview(t){modal("人工审核",`<p>${t.project?"请核对项目边界、每条结论的原文依据、待验证项和交付内容。规划用例不能当作实测结果。":t.capability_category?`请核对「${esc(categoryTitle(t.capability_category))}」各项候选资产的出处、判断依据、例外与转人工条件。批准后可导出当前版本。`:"请核对知识是否忠于来源、SOP 是否适合实际场景，以及边界和失败处理是否充分。"}</p><label for="review-note">审核意见</label><textarea id="review-note" placeholder="记录适用范围、修改意见或批准理由。"></textarea><label class="check-label"><input type="checkbox" id="review-confirm"><span>${t.project?"我已核对本版项目成果，允许导出文档。此次审核不授权实施或发布。":"我已核对来源与方法，允许导出本版本。后续仍需实践验证。"}</span></label><div id="form-error" class="error-text"></div><div class="form-footer"><button class="danger" id="reject">退回修改</button><button class="primary" id="approve">批准本版本</button></div>`);const submit=(decision,button)=>busy(button,async()=>{if(decision==="approve"&&!$("#review-confirm").checked)throw Error("请先确认已完成核对");if(!$("#review-note").value.trim())throw Error("请填写审核意见");await api(`/api/tasks/${t.id}/review`,{decision,note:$("#review-note").value,expected_version:t.version});closeModal();await openTask(t.id);toast(decision==="approve"?"本版本已批准，可导出":"已退回，旧结果仍保留");});$("#approve").onclick=e=>submit("approve",e.target);$("#reject").onclick=e=>submit("reject",e.target);}
async function exportTask(t){const r=await api(`/api/tasks/${t.id}/export`,{});await openTask(t.id);modal(t.project?"项目资料已导出":"已导出候选能力包",`<div class="notice">${t.project?"项目报告与证据已保存在本机，请按需下载。":t.capability_category?`企业能力资产已导出，可下载 Markdown 阅读，或下载 JSON 供其他工具使用。`:"文件已写入本地资产库。本次没有安装 Skill 或启动 Agent。"}</div><details id="export-location"><summary>查看本机保存位置</summary><p class="detail-meta"></p></details><div class="file-links">${(r.files||["knowledge.md","SOP.md","skill/SKILL.md","agent/AGENT.md","manifest.json"]).map(f=>`<a href="/api/tasks/${t.id}/download?file=${encodeURIComponent(f)}" download>${esc(f)}</a>`).join("")}</div>`);
    const location=$("#export-location");
    location.ontoggle=()=>location.querySelector("p").textContent=location.open?(r.path||r.directory||r.export_dir||""):"";
}
function showFeedback(t){modal("记录实践反馈",`<p class="hint">请记录使用场景、实际动作、结果与证据。反馈作为补充记录保存，不会覆盖原始知识或自动认定有效。</p><label for="feedback-text">实践记录</label><textarea id="feedback-text" rows="8"></textarea><div id="form-error" class="error-text"></div><div class="form-footer"><button class="primary" id="save-feedback">保存反馈</button></div>`);$("#save-feedback").onclick=e=>busy(e.target,async()=>{await api(`/api/tasks/${t.id}/feedback`,{text:$("#feedback-text").value});closeModal();await openTask(t.id);toast("实践反馈已保存");});}
function renderGuide(){$("#content").innerHTML=`<article class="guide">
<h2>选择蒸馏方向</h2>
<p><strong>知识蒸馏</strong>　把书籍、课程、截图或录音整理成知识卡片、SOP、Skill 和 Agent 规范。先选提炼重点，勾选资料后创建一项任务。</p>
<p><strong>项目蒸馏</strong>　填写项目名称、目标和验收场景。可以按份标注参考资料的用途。没有附件时，系统会将你的描述作为需求资料收录，实际运行情况仍待验证。</p>
<ul><li>项目规划　判断能否复用现有能力，比较选型、成本、风险与首版路线。</li>
<li>只读梳理　从证据还原现状、组件与调用链，列出未核实的环节。</li>
<li>对标制作　提炼可借鉴的需求，形成原创方案、实施任务书和验收用例。</li>
<li>先查再改　保留改前依据，补充差异、改造任务、回归用例与恢复方法。</li></ul>
<p>项目任务只处理选中的资料与简报。填写项目路径不会让工作台自动读取该目录。将任务包交给 Codex，回填 JSON 后逐条核对引文，审核通过后导出项目报告和证据表。规划与改造任务还可导出需求验收表，实施和发布需另外安排。</p>
<p><strong>企业能力蒸馏</strong>　从具体岗位场景和业务问题出发，提炼可复用的能力并记录试用反馈。</p>
<h2>整理资料库</h2>
<p>选择多份资料，可以指定分类、加入合集、合并蒸馏或删除。一份资料可以归入一个分类，同时加入多个合集。点击「管理分类」可以新建、重命名或删除分类。</p>
<p>搜索名称、分类或合集，按类型、状态、收录日期和任务引用组合筛选。表头全选覆盖全部匹配资料。更改筛选保留已选项，切换资料库顶部标签则清空选择。</p>
<p>「加入合集」保存资料组合，打开合集可以合并为一个蒸馏任务。删除资料会移至回收站，原件与原有证据仍保留。还原或重新导入相同内容可以继续使用。</p>
<p>在「回收站」点击「永久删除」，或勾选多份资料批量操作。核对清单并输入「永久删除」后，记录和库内副本会被清除，无法还原。历史任务已锁定的证据、已有导出文件和备份会保留。再次导入会生成新记录。</p>
<h2>整理蒸馏任务</h2>
<p>在「蒸馏任务」点击行尾的「•••」，可设置分类、加入合集或移入回收站。勾选多项即可批量操作。任务与资料各有自己的分类、合集和回收站。任务合集中的结果和审核进度彼此独立。</p>
<p>搜索任务名称或蒸馏目标，按类型、分类和状态筛选。展开「更多筛选」，还可以按来源数量、企业能力类别和创建日期筛选。</p>
<p>移入回收站后，任务和关联能力资产暂时隐藏。还原任务可继续使用。永久删除会清除任务、结果和审核试用记录，原资料和已导出文件保留。</p>
<h2>从资料，到可执行的方法</h2><ol><li><strong>收录资料。</strong>导入文件、文件夹，或粘贴文本、链接。相同内容只保存一份来源，原文件不会被修改。</li><li><strong>提取并检查证据。</strong>文本资料直接检查提取结果；图片、录音和视频可尝试本机自动 OCR/ASR，也可人工补充。识别误差、说话人和画面上下文都需要核对。</li><li><strong>写清用途。</strong>创建蒸馏任务，说明希望帮助谁、完成什么任务、有哪些约束。</li><li><strong>交给 Codex。</strong>项目和企业任务可点击「交给 Codex 深度蒸馏」，复制指令到有本机文件权限的对话，完成后在「回填蒸馏结果」中读取本机结果。也可下载任务包，手动回填 JSON。交给模型前先核对资料是否允许使用。</li><li><strong>审核并导出。</strong>先预检结构、引文和来源覆盖，再核对适用性。批准后进入「能力资产库」记录真实案例、凭据和结果。审核通过后导出知识、SOP、Skill 和 Agent 规范。</li><li><strong>记录实践。</strong>使用方法后补充真实结果。生成过、审核过、实践有效，是三个不同阶段。</li></ol><h2>企业能力任务</h2><p>从导航进入「企业能力蒸馏」，按岗位场景选择类别并写下具体问题。可勾选已收录的资料，也可把整个文件夹合成一项任务。任务包会给出该类别的专用结构。回填后逐项核对资产、依据和例外，经审核可下载 capabilities.md 和 capabilities.json。</p><h2>从公开链接收录</h2><p>在「导入资料」中选「粘贴链接」，粘贴一条公开链接或含链接的分享文案。点击「解析链接」，核对正文、商品信息或字幕，再选「仅收录」或「收录并蒸馏」。修改过的正文会标为人工整理。资料详情可回看来源，资料库可按「网页链接」筛选。</p>
<p>解析时会访问链接和公开字幕，不使用你的登录状态。视频简介只作为简介。公开音视频直链可在确认后下载到本机提取文字，限 1 GiB，超出时可用文件导入。需要登录、动态加载或无法读取的内容，可在原链接下补充文字或单独上传本地文件。请只导入有权使用的内容，并核对来源、时效和价格。</p><h2>资料提取范围</h2><p>文本文档可直接提取；DOCX 提取段落与表格中的文字；PDF 依赖本机已安装的 pypdf。复杂排版、图片和扫描页需人工核查。图片与音视频的自动提取依赖本机已安装的开源 OCR/ASR 工具；音频转写可能有错字、漏字和说话人缺失，视频抽帧 OCR 只覆盖抽取帧中的文字，不等于完整画面理解。</p><p>单文件上限 ${esc(formatBytes(config.max_file_bytes||20*1024*1024*1024))}，大文件按块上传到本机。大书建议按章节拆分任务，以便检查知识覆盖范围。网页不调用模型 API，不会冒充自动运行 Codex。</p><h2>资产在哪里</h2><p>当前数据目录：<code>${esc(config.data_dir)}</code>。SQLite 保存任务与审核状态，原件和产物保存为本地文件。备份时请先停止服务，再复制整个数据目录；恢复到原路径后启动，不能只备份一个数据库文件。</p><h2>Skill 与 Agent 的区别</h2><p>Skill 是明确输入、步骤、验证标准的能力说明。Agent 规范描述角色、任务和权限。这里生成的都是候选文件；未自动安装、未授予工具权限、未启动自治执行。</p><h2>恢复与重做</h2><p>审核退回后可提交新结果版本，旧版本保留。补充文字证据不会更改旧任务锁定的证据；需要使用新证据时创建新任务。没有人工批准，不能导出能力包。</p></article>
<section class="galaxy-card" aria-labelledby="galaxy-figma">
  <h2 id="galaxy-figma">Galaxy UI 与 Figma</h2>
  <p>将 DistillDesk 的导入按钮、卡片和文件表单设计稿拖入 Figma，或打开原组件并使用 Copy for Figma。</p>
  <a href="/galaxy-figma.svg" download>下载组件设计稿</a>
  <a href="https://uiverse.io/AKHILJITH-VN/curly-lionfish-0">按钮原组件</a>
  <a href="https://uiverse.io/Ali-Tahmazi99/curly-insect-62">卡片原组件</a>
  <a href="https://uiverse.io/Cksunandh/purple-zebra-43">表单原组件</a>
</section>`;}
(async()=>{
    try{
        config=await api("/api/config");
        if(config.demo){
            $("#demo-strip").hidden=false;
            $("#demo-help").onclick=()=>modal("从一条引文开始",`
                <p>这里是独立示例库。四份笔记讲述同一个虚构案例，用户明明有三篇笔记，却只导出了一篇。</p>
                <ol class="demo-steps"><li>进入「蒸馏任务」，打开「从反馈到复现」，点击知识卡上的「核对原文」，查看高亮的出处。</li>
                <li>打开「导出前，让用户看清选择范围」，对照证据、需求与验收用例，再决定是否通过。</li>
                <li>桌面版用「工作区」菜单切换到个人资料库。源码版在启动终端按 Ctrl+C，再运行 <code>python3 server.py</code>，切换到独立的个人资料库。</li></ol>
                <p class="quiet">样例由作者手写。审核只针对示例，未调用模型。请勿在演示中导入私人资料。</p>`);
        }
        await loadCategories().catch(()=>{});
        const route=window.location?.hash?.slice(1)||(config.demo?"tasks":"sources");
        await navigate(route==="task-trash"?"tasks":["knowledge","project","enterprise","tasks","assets","community","guide"].includes(route)?route:"sources");
        if(route==="link"&&page==="sources")showImport("link");
        if(route==="task-trash"&&page==="tasks"&&$(".library"))changeScope("trash");
        if(route==="trash"&&page==="sources"&&$(".library"))changeScope("trash");
        api("/api/extraction/capabilities").then(value=>{extractionCapabilities=value;}).catch(()=>{});
    }catch(e){toast("工作台连接失败："+e.message,true);}
})();
