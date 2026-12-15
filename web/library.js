"use strict";

// One set of organisation controls, two separate snapshots, selections and write endpoints.
const mediaNames={document:"文档",text:"文本",image:"图片",video:"视频",audio:"音频"};
const projectModeNames={plan:"项目规划",A:"只读梳理",B:"对标制作",C:"先查再改"};
function taskTypeName(task){
    if(task.project_mode)return "项目蒸馏 · "+projectModeNames[task.project_mode];
    return task.capability_category?categoryTitle(task.capability_category):"通用知识蒸馏";
}
const libraryIcons={
    all:"M3 5h7l2 3h9v12H3z",
    uncategorized:"M3 6h18v13H3z M3 13h5l2 3h4l2-3h5",
    collections:"m12 3 10 5-10 5L2 8z M2 12l10 5 10-5 M2 16l10 5 10-5",
    trash:"M3 6h18M9 6V3h6v3M5 6l1 15h12l1-15M10 10v7m4-7v7",
    search:"M17 10a7 7 0 1 1-14 0 7 7 0 1 1 14 0Zm-2 5 6 6",
    filter:"M3 7h6m4 0h8M3 17h11m4 0h3M9 4v6m9 4v6",
    category:"M3 3h9l9 9-9 9-9-9z M7 7h.2",
    document:"M5 3h9l5 5v13H5zM14 3v6h5m-10 4h6m-6 4h4",
    text:"M4 5h16M4 10h13M4 15h16M4 20h9",
    video:"M3 5h18v14H3zM10 9l5 3-5 3z",
    audio:"M8 17V5l12-2v12M8 9l12-2M8 17a3 3 0 1 1-6 0 3 3 0 1 1 6 0Zm12-2a3 3 0 1 1-6 0 3 3 0 1 1 6 0Z",
    image:"M3 4h18v16H3z M3 16l6-6 6 6 3-3 3 3 M16 8h.2",
    restore:"M4 12a8 8 0 1 1 2 6M4 6v6h6",
    merge:"M4 5h3c5 0 5 7 10 7h4M4 19h3c5 0 5-7 10-7m0-4 4 4-4 4",
    edit:"M15 5l4 4M4 20l5-1L21 7l-4-4L5 15z",
    plus:"M12 4v16M4 12h16",
};
function libIcon(key){
    return `<svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="${libraryIcons[key]||libraryIcons.document}"/></svg>`;
}
const selectedTasks=new Set();
const taskCatalog={page:"tasks",api:"/api/task-library",key:"tasks",ids:"task_ids",noun:"任务",unit:"项"};
const sourceCatalog={page:"sources",api:"/api/library",key:"sources",ids:"source_ids",noun:"资料",unit:"份"};
let catalog=sourceCatalog;
const taskMode=()=>catalog===taskCatalog;
const picked=()=>taskMode()?selectedTasks:selectedSources;
const allItems=()=>libraryIndex[catalog.key];
const countLabel=n=>n+" "+catalog.unit+catalog.noun;
let activeItems=[];
function freshLibrary(scope="all",collectionId=null){
    return {scope,collectionId,search:"",category:"",type:"",status:"",usage:"",task:"",capability:"",start:"",end:"",order:scope==="trash"?"trashed":taskMode()?"updated":"newest",more:false,limit:40};
}
let libraryView=freshLibrary();
let libraryIndex={sources:[],categories:[],collections:[]};
let categoryNames=new Map(),collectionNames=new Map(),itemIndex=new Map();
const libraryText=s=>String(s??"").normalize("NFKC").toLowerCase().trim();
const inTrash=()=>libraryView.scope==="trash";
const currentCollection=()=>libraryIndex.collections.find(c=>c.id===libraryView.collectionId);
const librarySelection=()=>[...picked()].map(id=>itemIndex.get(Number(id))).filter(Boolean);
const dayFormat=new Intl.DateTimeFormat("sv-SE",{timeZone:"Asia/Shanghai",year:"numeric",month:"2-digit",day:"2-digit"});
function libraryDay(value){
    const day=new Date(value);
    return isNaN(day.getTime())?"":dayFormat.format(day);
}
function libraryRows(items,view){
    const tokens=libraryText(view.search).split(/\s+/).filter(Boolean);
    const rows=items.filter(s=>{
        if(Boolean(s.trashed_at)!==(view.scope==="trash"))return false;
        if(view.scope==="uncategorized"&&s.category_id!=null)return false;
        if(view.collectionId&&!s.collection_ids.includes(view.collectionId))return false;
        if(view.category&&String(s.category_id)!==view.category)return false;
        if(view.status&&s.displayStatus!==view.status)return false;
        if(view.type==="link"?!s.links?.length:view.type&&s.filterType!==view.type)return false;
        if(view.capability&&s.capability_category!==view.capability)return false;
        if(view.usage&&s.filterUsage!==view.usage)return false;
        if(view.task&&!s.task_ids?.includes(Number(view.task)))return false;
        if((view.start&&s.day<view.start)||(view.end&&s.day>view.end))return false;
        return tokens.every(t=>s.searchText.includes(t));
    });
    return rows.sort((a,b)=>{
        if(view.order==="name")return a.title.localeCompare(b.title,"zh-CN",{numeric:true})||a.id-b.id;
        if(view.order==="updated")return b.updated_at.localeCompare(a.updated_at)||b.id-a.id;
        if(view.order==="version")return b.version-a.version||b.id-a.id;
        if(view.order==="segments")return b.segment_count-a.segment_count||b.id-a.id;
        if(view.order==="oldest")return a.created_at.localeCompare(b.created_at)||a.id-b.id;
        if(view.order==="trashed")return b.trashed_at.localeCompare(a.trashed_at)||b.id-a.id;
        return b.created_at.localeCompare(a.created_at)||b.id-a.id;
    });
}
function applySnapshot(snapshot){
    libraryIndex=snapshot;
    categoryNames=new Map(snapshot.categories.map(c=>[c.id,c.name]));
    collectionNames=new Map(snapshot.collections.map(c=>[c.id,c.name]));
    itemIndex=new Map(allItems().map(s=>[s.id,s]));
    for(const s of allItems()){
        s.day=libraryDay(s.created_at);
        s.displayStatus=taskMode()&&s.latest_version_status==="REJECTED"?"REJECTED":s.status;
        s.filterType=taskMode()?(s.project_mode?"project":s.capability_category?"enterprise":"general"):s.media_type;
        s.filterUsage=taskMode()?(s.source_count>1?"multiple":"single"):(s.task_count?"used":"unused");
        const extra=taskMode()?["#"+s.id,s.purpose,s.capability_category,taskTypeName(s)]:
            (s.links||[]).map(link=>link.url+" "+linkKinds[link.kind]+" "+linkMethods[link.method]);
        s.searchText=libraryText([s.title,...extra,categoryNames.get(s.category_id),...s.collection_ids.map(id=>collectionNames.get(id))].join(" "));
    }
    activeItems=allItems().filter(s=>!s.trashed_at);
    if(!taskMode()&&libraryView.task&&!snapshot.tasks?.some(t=>String(t.id)===libraryView.task))libraryView.task="";
    if(libraryView.category&&!categoryNames.has(Number(libraryView.category)))libraryView.category="";
    if(libraryView.collectionId&&!currentCollection())libraryView=freshLibrary("collections");
    for(const id of picked()){
        const row=itemIndex.get(Number(id));
        if(!row||Boolean(row.trashed_at)!==inTrash()||(libraryView.collectionId&&!row.collection_ids.includes(libraryView.collectionId)))picked().delete(id);
    }
}
function enterLibrary(snapshot,plan){
    catalog=page==="tasks"?taskCatalog:sourceCatalog;
    picked().clear();
    libraryView=freshLibrary();
    applySnapshot(snapshot);
    const requested=plan?.sourceIds||[];
    requested.forEach(id=>{
        if(itemIndex.has(id)&&!itemIndex.get(id).trashed_at)picked().add(String(id));
    });
    renderLibrary();
    if(requested.length>picked().size)toast("上轮部分资料已删除，仅预选了仍可使用的资料。");
}
function changeScope(scope,collectionId=null){
    picked().clear();
    libraryView=freshLibrary(scope,collectionId);
    syncLibraryRoute();
    renderLibrary();
}
function syncLibraryRoute(){
    const route=taskMode()?(inTrash()?"#task-trash":"#tasks"):(inTrash()?"#trash":window.location.pathname+window.location.search);
    if(window.history)window.history.replaceState(null,"",route);
}
function libOptions(entries,selected){
    return entries.map(([value,label])=>`<option value="${esc(value)}"${String(value)===String(selected)?" selected":""}>${esc(label)}</option>`).join("");
}
function extraFilters(v){
    return [v.usage,v.task,v.capability,v.start,v.end].filter(Boolean).length;
}
function advancedFilters(v){
    if(taskMode()){
        const capabilities=[["","全部能力类别"],...capabilityCategories.map(c=>[c.id,c.id+" · "+c.name])];
        return `<select id="usage-filter" aria-label="来源数量">${libOptions([["","全部来源数量"],["single","单份资料"],["multiple","多份资料"]],v.usage)}</select>
            <select id="capability-filter" aria-label="企业能力类别">${libOptions(capabilities,v.capability)}</select>
            <span>创建日期</span>`;
    }
    const tasks=[["","全部蒸馏任务"],...(libraryIndex.tasks||[]).map(t=>[t.id,"#"+t.id+" · "+t.title])];
    return `<select id="usage-filter" aria-label="任务引用筛选">${libOptions([["","全部引用情况"],["used","已被任务引用"],["unused","未被任务引用"]],v.usage)}</select>
        <select id="task-filter" aria-label="按蒸馏任务筛选">${libOptions(tasks,v.task)}</select>
        <span>收录日期</span>`;
}
function libraryToolbar(){
    const v=libraryView,extra=extraFilters(v);
    const types=[["","全部类型"],...(taskMode()?[["general","知识蒸馏"],["project","项目蒸馏"],["enterprise","企业能力蒸馏"]]:[["link","网页链接"],...Object.entries(mediaNames)])];
    const statuses=taskMode()?["WAITING_INPUT","WAITING_RESULT","WAITING_REVIEW","REJECTED","APPROVED","EXPORTED"]:["READY","WAITING_INPUT"];
    const categories=[["","全部分类"],...categoryNames];
    const orders=taskMode()?[["updated","最近更新"],["newest","最新创建"],["oldest","最早创建"],["name","按名称"],["version","版本最高"]]:[["newest","最新收录"],["oldest","最早收录"],["name","按名称"],["segments","证据最多"]];
    if(inTrash())orders.unshift(["trashed","最近删除"]);
    return `<div class="lib-tools">
        <div class="lib-search">${libIcon("search")}<input type="search" id="search" aria-label="搜索${taskMode()?"蒸馏任务":"资料"}" placeholder="${taskMode()?"搜索任务、目标、分类或合集":"搜索名称、分类或合集"}" value="${esc(v.search)}"></div>
        ${v.scope==="uncategorized"?"":`<select id="category-filter" aria-label="分类筛选">${libOptions(categories,v.category)}</select>`}
        <select id="type-filter" aria-label="类型筛选">${libOptions(types,v.type)}</select>
        <select id="filter" aria-label="状态筛选">${libOptions([["","全部状态"],...statuses.map(key=>[key,labels[key]])],v.status)}</select>
        <button id="more-filters" aria-expanded="${v.more}" aria-controls="advanced-filters">${libIcon("filter")}更多筛选${extra?" · "+extra:""}</button>
    </div>
    <div id="advanced-filters" class="lib-advanced" ${v.more?"":"hidden"}>
        ${advancedFilters(v)}
        <input type="date" id="date-start" aria-label="开始日期" value="${esc(v.start)}"><span>至</span>
        <input type="date" id="date-end" aria-label="结束日期" value="${esc(v.end)}">
    </div>
    <div class="lib-results"><span id="match-count"></span><button class="lib-link" id="reset-filters" hidden>清除筛选</button>
        <select id="library-order" aria-label="排序">${libOptions(orders,v.order)}</select>
    </div>
    <div id="selection-bar" hidden></div><div id="list"></div>`;
}
function renderLibrary(){
    const v=libraryView, group=currentCollection();
    const groups=v.scope==="collections"&&!group;
    const scopes=[["all","全部"+catalog.noun,activeItems.length],["uncategorized","未分类",activeItems.filter(s=>!s.category_id).length],
        ["collections",catalog.noun+"合集",collectionNames.size],["trash","回收站",allItems().length-activeItems.length]];
    const trashHint=taskMode()?"还原后可继续处理任务。永久删除会清除任务及其结果，原资料与已导出文件保留。":"还原可恢复资料和原有归类。永久删除后无法还原，历史任务已锁定的证据仍会保留。";
    $("#content").innerHTML=`<div class="library">
        ${libraryPlan?`<div class="notice capability-selection"><div><strong>${esc(categoryTitle(libraryPlan.category))}</strong><p>${esc(libraryPlan.purpose)}</p>
        <span>${libraryPlan.sourceIds?"已预选上轮可用资料。增减凭据后，按最新提取版本创建独立任务。":"勾选下方资料，合并为一个企业能力任务。"}</span></div>
        <div><button id="plan-folder">导入文件夹</button><button class="lib-link" id="leave-plan">退出选材</button></div></div>`:""}
        <div class="lib-tabs">${scopes.map(([key,label,count])=>`<button data-scope="${key}" aria-pressed="${key===v.scope}">${libIcon(key)}<span>${label}</span><small>${count}</small></button>`).join("")}
            <button id="manage-categories">${libIcon("category")}管理分类</button>
        </div>
        ${group?`<div class="lib-group-title"><button class="lib-link" id="back-to-groups">← 全部合集</button><h2>${esc(group.name)}</h2>
        <button data-rename-collection="${group.id}">重命名</button>${taskMode()?"":`<button id="merge-group" class="primary">${libIcon("merge")}合并蒸馏</button>`}</div>`:""}
        ${inTrash()?`<p class="lib-info">${trashHint}</p>`:""}
        ${groups?collectionsHtml():libraryToolbar()}
    </div>`;
    document.querySelectorAll("[data-scope]").forEach(b=>b.onclick=()=>changeScope(b.dataset.scope));
    $("#manage-categories").onclick=manageCategories;
    if(libraryPlan){
        $("#plan-folder").onclick=()=>showImport("folder",libraryPlan);
        $("#leave-plan").onclick=()=>{libraryPlan=null;renderLibrary();};
    }
    if(groups){bindCollections();return;}
    if(group){
        $("#back-to-groups").onclick=()=>changeScope("collections");
        $("[data-rename-collection]").onclick=()=>editGroup("collection",group);
        if(!taskMode())$("#merge-group").onclick=()=>showCombinedTask(libraryRows(allItems(),libraryView),group.name);
    }
    const fields={"search":"search","category-filter":"category","type-filter":"type","filter":"status","usage-filter":"usage","task-filter":"task","capability-filter":"capability","date-start":"start","date-end":"end","library-order":"order"};
    for(const [id,key] of Object.entries(fields)){
        const el=$("#"+id);
        if(el)el[key==="search"?"oninput":"onchange"]=()=>{
            v[key]=el.value;
            if(key==="task"&&v.task&&v.usage==="unused")v.usage=$("#usage-filter").value="";
            if(key==="usage"&&v.usage==="unused")v.task=$("#task-filter").value="";
            if(key==="capability"&&v.capability)v.type=$("#type-filter").value="enterprise";
            if(key==="type"&&v.type!=="enterprise"&&v.capability)v.capability=$("#capability-filter").value="";
            v.limit=40;renderLibraryRows();
        };
    }
    $("#more-filters").onclick=()=>{
        v.more=!v.more;
        $("#advanced-filters").hidden=!v.more;
        $("#more-filters").setAttribute("aria-expanded",String(v.more));
    };
    $("#reset-filters").onclick=()=>{
        libraryView=freshLibrary(v.scope,v.collectionId);
        renderLibrary();
    };
    renderLibraryRows();
}
function taskName(t){
    const type=taskTypeName(t);
    const title=inTrash()?`<strong class="task-title">${esc(t.title)}</strong>`:
        `<button class="row-link" data-task="${t.id}" title="${esc(t.title)}">${esc(t.title)}</button>`;
    return `<div class="lib-file"><span class="lib-icon ${t.capability_category?"":"text"}">${libIcon(t.capability_category?"collections":"document")}</span><div>
        ${title}<span class="task-purpose" title="${esc(t.purpose)}">${esc(t.purpose)}</span>
        <small>#${t.id} · ${esc(type)} · ${t.source_count} 份资料 · ${t.version?"V"+t.version:"暂无结果"}${t.collection_ids.length?" · "+t.collection_ids.length+" 个合集":""}</small>
    </div></div>`;
}
function sourceName(s){
    const matches=s.title.match(/\.([a-z0-9]{1,6})$/i);
    const type=s.links?.length?"链接 · "+linkMethods[s.links[0].method]:
        s.media_type==="text"?"文本":matches?matches[1].toUpperCase():mediaNames[s.media_type]||"文档";
    return `<div class="lib-file"><span class="lib-icon ${esc(s.media_type)}">${libIcon(s.media_type)}</span><div>
        <button class="row-link" data-source="${s.id}" title="${esc(s.title)}">${esc(s.title)}</button>
        <small>${esc(type)} · ${s.segment_count} 个片段${s.task_count?" · "+s.task_count+" 项任务":""}${s.collection_ids.length?" · "+s.collection_ids.length+" 个合集":""}</small>
    </div></div>`;
}
function libraryRow(s){
    const id=s.id,category=categoryNames.get(s.category_id),checked=picked().has(String(id));
    const status=s.trashed_at&&!taskMode()?`<span class="tag neutral">已删除</span>`:tag(s.displayStatus);
    return `<tr class="lib-row${checked?" picked":""}">
      <td><input type="checkbox" data-select-${taskMode()?"task":"source"}="${id}" aria-label="选择 ${esc(s.title)}" ${checked?"checked":""}></td>
      <td>${taskMode()?taskName(s):sourceName(s)}</td>
      <td>${inTrash()?esc(category||"未分类"):`<button class="lib-cat ${category?"":"muted"}" data-classify="${id}" aria-label="设置分类 · ${esc(s.title)}">${esc(category||"未分类")}</button>`}</td>
      <td>${status}</td><td>${inTrash()?libraryDay(s.trashed_at):s.day}</td>
      <td>${inTrash()?`<div class="trash-actions">
        <button class="lib-link" data-options="${id}" aria-label="还原 · ${esc(s.title)}">还原</button>
        <button class="lib-link danger" data-purge="${id}" aria-label="永久删除 · ${esc(s.title)}">永久删除</button>
      </div>`:`<button class="lib-more" data-options="${id}" aria-label="管理 · ${esc(s.title)}" title="管理${catalog.noun}">•••</button>`}</td>
    </tr>`;
}
function renderLibraryRows(){
    const v=libraryView,rows=libraryRows(allItems(),v);
    const filtered=Boolean(v.search||v.type||v.category||v.status||extraFilters(v));
    $("#match-count").textContent=`${filtered?"筛选结果":"共"} ${countLabel(rows.length)}`;
    $("#reset-filters").hidden=!filtered;
    if(currentCollection()&&!taskMode()){
        $("#merge-group").disabled=!rows.length;
        $("#merge-group").textContent=filtered?`合并筛选结果（${rows.length}）`:"合并蒸馏";
    }
    const extra=extraFilters(v);
    $("#more-filters").innerHTML=libIcon("filter")+"更多筛选"+(extra?" · "+extra:"");
    const invalidRange=v.start&&v.end&&v.start>v.end;
    const message=invalidRange?"开始日期不能晚于结束日期":filtered?"没有符合筛选条件的"+catalog.noun:inTrash()?"回收站为空":
        currentCollection()?"合集里暂无可用"+catalog.noun:v.scope==="uncategorized"?"没有待分类的"+catalog.noun:taskMode()?"还没有蒸馏任务":"收录第一份资料";
    $("#list").innerHTML=rows.length?`<table class="lib-table${inTrash()?" trash-table":""}">
        <thead><tr><th><input type="checkbox" id="select-visible" aria-label="选择全部 ${rows.length} ${catalog.unit}筛选结果"></th>
        <th>${taskMode()?"蒸馏任务":"资料名称"}</th><th>分类</th><th>状态</th><th>${inTrash()?"删除":taskMode()?"创建":"收录"}时间</th><th>操作</th></tr></thead>
        <tbody>${rows.slice(0,v.limit).map(libraryRow).join("")}</tbody></table>
        ${rows.length>v.limit?`<button id="show-more">再显示 ${Math.min(40,rows.length-v.limit)} ${catalog.unit}（剩余 ${rows.length-v.limit} ${catalog.unit}）</button>`:""}`:
        `<div class="lib-empty"><strong>${message}</strong>${filtered?"请修改条件或清除筛选。":inTrash()?"移入回收站的"+catalog.noun+"可以在这里还原。":'<button id="empty-action"></button>'}</div>`;
    if($("#empty-action")){
        const first=!activeItems.length&&!currentCollection();
        $("#empty-action").textContent=first?(taskMode()?"前往资料库":"导入资料"):"前往全部"+catalog.noun;
        if(first){
            const examples=document.createElement("button");
            examples.id="browse-examples";
            examples.textContent="浏览案例与模板 →";
            examples.onclick=()=>navigate("community");
            $("#empty-action").after(examples);
        }
        $("#empty-action").onclick=first?(taskMode()?()=>navigate("sources"):openImportFromPage):()=>changeScope("all");
    }
    if($("#show-more"))$("#show-more").onclick=()=>{v.limit+=40;renderLibraryRows();};
    const all=$("#select-visible");
    if(all)all.onchange=()=>{
        for(const s of rows)all.checked?picked().add(String(s.id)):picked().delete(String(s.id));
        renderLibraryRows();
    };
    document.querySelectorAll("[data-select-source],[data-select-task]").forEach(el=>el.onchange=()=>{
        const id=el.dataset.selectTask||el.dataset.selectSource;
        el.checked?picked().add(id):picked().delete(id);
        el.closest("tr").classList.toggle("picked",el.checked);
        selectionBar(rows);
    });
    document.querySelectorAll("[data-task]").forEach(b=>b.onclick=()=>openTask(b.dataset.task));
    document.querySelectorAll("[data-source]").forEach(b=>b.onclick=()=>openSource(b.dataset.source));
    document.querySelectorAll("[data-purge]").forEach(b=>b.onclick=()=>purgeItems([itemIndex.get(+b.dataset.purge)]));
    document.querySelectorAll("[data-classify]").forEach(b=>b.onclick=()=>assignGroup("category",[itemIndex.get(+b.dataset.classify)]));
    document.querySelectorAll("[data-options]").forEach(b=>b.onclick=()=>{
        const row=itemIndex.get(+b.dataset.options);
        if(inTrash())restoreItems([row]);else itemMenu(row);
    });
    selectionBar(rows);
}

function selectionBar(rows){
    const count=picked().size,matched=rows.filter(s=>picked().has(String(s.id))).length;
    const outside=count-matched, all=$("#select-visible");
    if(all){
        all.checked=matched===rows.length;
        all.indeterminate=matched>0&&matched!==rows.length;
    }
    const bar=$("#selection-bar");
    bar.hidden=!count;
    bar.innerHTML=count?`<div class="picked-count">
            <strong id="selected-count">已选 ${count} ${catalog.unit}${outside?`，含筛选外 ${outside} ${catalog.unit}`:""}</strong>
            <button class="lib-link" id="clear-selection">取消选择</button>
        </div>
        <div class="batch-buttons">${inTrash()?`<button class="primary" id="restore">${libIcon("restore")}还原</button>
            <button class="danger" id="purge">${libIcon("trash")}永久删除</button>`:`
            <button id="categorize">${libIcon("category")}分类</button>
            <button id="collect">${libIcon("collections")}加入合集</button>
            ${currentCollection()?'<button id="detach">移出合集</button>':""}
            <button id="trash" class="danger">${libIcon("trash")}删除</button>
            ${taskMode()||libraryPlan?"":'<button id="project-sources">项目蒸馏</button>'}
            ${taskMode()?"":`<button class="primary" id="combine-sources">${libIcon("merge")}${libraryPlan?"创建企业能力任务":"合并蒸馏"}</button>`}`}
        </div>`:"";
    if(!count)return;
    $("#clear-selection").onclick=()=>{picked().clear();renderLibraryRows();};
    if(inTrash()){
        $("#restore").onclick=()=>restoreItems(librarySelection());
        $("#purge").onclick=()=>purgeItems(librarySelection());
        return;
    }
    $("#categorize").onclick=()=>assignGroup("category",librarySelection());
    $("#collect").onclick=()=>assignGroup("collection",librarySelection());
    $("#trash").onclick=()=>trashItems(librarySelection());
    if(currentCollection())$("#detach").onclick=()=>removeFromCollection(librarySelection());
    if($("#project-sources"))$("#project-sources").onclick=()=>navigate("project",{source_ids:librarySelection().map(s=>s.id)});
    if(!taskMode())$("#combine-sources").onclick=()=>showCombinedTask(librarySelection(),currentCollection()?.name);
}

const formError='<div class="error-text" role="alert" id="form-error"></div>';
function nameList(items){
    return `<details class="lib-chosen"><summary>查看所选${catalog.noun}（${items.length}）</summary>
        <ul class="folder-list">${items.map(s=>`<li>${esc(s.title)}</li>`).join("")}</ul></details>`;
}
function libSubmit(id,label,danger=false){
    return `${formError}<div class="form-footer"><button type="button" id="lib-cancel">取消</button>
        <button class="${danger?"danger":"primary"}" id="${id}">${label}</button></div>`;
}
function forCurrentLibrary(action){
    const target=catalog,snapshot=libraryIndex,visit=navigationId;
    return e=>{
        if(visit!==navigationId||page!==target.page||target!==catalog||snapshot!==libraryIndex){
            toast("列表已更新，请重新选择后操作。",true);
            return;
        }
        return action(e);
    };
}
function onLibSubmit(id,action){
    $("#lib-cancel").onclick=closeModal;
    $("#"+id).onclick=forCurrentLibrary(e=>busy(e.currentTarget,action));
}
async function refreshLibrary(preserve=true){
    const visit=++navigationId;
    stopExtractionPoll();
    const snapshot=await api(catalog.api);
    if(page!==catalog.page||visit!==navigationId)return;
    currentSource=null;
    currentTask=null;
    if(!preserve)picked().clear();
    applySnapshot(snapshot);
    renderLibrary();
}
async function changeLibrary(body,message,{showCategories=false}={}){
    const target=catalog,visit=navigationId;
    if(page!==target.page)throw Error("页面已切换，请返回列表重试");
    const result=await api(target.api,body);
    if(page===target.page&&catalog===target&&visit===navigationId){
        if($("#modal").open)closeModal();
        for(const id of body[target.ids]||[])picked().delete(String(id));
        await refreshLibrary();
        if(showCategories&&page===target.page)manageCategories();
    }
    toast(typeof message==="function"?message(result):message);
}
function memberIds(items){
    return {[catalog.ids]:items.map(s=>s.id)};
}
function assignGroup(kind,items){
    const isCat=kind==="category",label=isCat?"分类":"合集", map=isCat?categoryNames:collectionNames;
    const choices=[["new","＋ 新建"+label],...map];
    if(isCat)choices.push(["","取消分类，移到未分类"]);
    const current=items[0]?.category_id;
    const initial=isCat&&current&&items.every(s=>s.category_id===current)?current:map.size?map.keys().next().value:"new";
    const hint=isCat?`每${catalog.unit}${catalog.noun}归入一个分类，修改分类不会影响已有合集。`:
        taskMode()?"同一项任务可以加入多个合集。各任务的结果和审核进度独立保留。":"同一份资料可加入多个合集。后续可将整个合集合并成一个任务。";
    modal(isCat?"设置"+catalog.noun+"分类":"加入"+catalog.noun+"合集",`<p class="hint">${hint}</p>
        ${nameList(items)}
        <div class="lib-form"><label for="set-${kind}">为 ${countLabel(items.length)}选择${label}</label>
        <select id="set-${kind}">${libOptions(choices,initial)}</select>
        <div id="new-group"><label for="${kind}-name">新${label}名称</label>
        <input id="${kind}-name" maxlength="80" placeholder="${isCat?"例如 售后服务":"例如 退换货流程复盘"}"></div></div>
        ${libSubmit("apply-"+kind,isCat?"确认分类":"加入合集")}`);
    const select=$("#set-"+kind),name=$("#"+kind+"-name");
    select.onchange=()=>{$("#new-group").hidden=select.value!=="new";};
    select.onchange();
    if(initial==="new")name.focus();
    onLibSubmit("apply-"+kind,async()=>{
        const members=memberIds(items);
        if(select.value==="new"){
            if(!name.value.trim())throw Error("请填写"+label+"名称");
            return changeLibrary({action:isCat?"create_and_categorize":"create_collection",name:name.value.trim(),...members},
                isCat?`已将 ${countLabel(items.length)}归入新分类`:`已创建合集，收录 ${countLabel(items.length)}`);
        }
        if(isCat)return changeLibrary({action:"categorize",...members,category_id:select.value?Number(select.value):null},select.value?"已更新分类":"已取消分类");
        return changeLibrary({action:"add_to_collection",...members,collection_id:Number(select.value)},r=>r.count?`已加入 ${countLabel(r.count)}`:"所选"+catalog.noun+"已在合集中");
    });
}
function manageCategories(){
    const counts=new Map();
    for(const s of activeItems)counts.set(s.category_id,(counts.get(s.category_id)||0)+1);
    modal("管理分类",`<div class="lib-form"><label for="new-category">新建分类</label><div class="lib-inline">
        <input id="new-category" maxlength="80" placeholder="例如 商品、运营、客服"><button class="primary" id="add-category">新建</button></div></div>
        ${formError}
        <p class="hint">点击分类名称查看${catalog.noun}。删除分类会把相关${catalog.noun}移到「未分类」。</p>
        ${libraryIndex.categories.map(c=>`<div class="lib-managed"><button class="lib-link" data-go-category="${c.id}">${esc(c.name)}（${counts.get(c.id)||0}）</button>
        <button data-rename-category="${c.id}">重命名</button><button data-delete-category="${c.id}" class="danger">删除</button></div>`).join("")||'<p class="quiet">还没有自定义分类。</p>'}`);
    $("#add-category").onclick=forCurrentLibrary(e=>busy(e.currentTarget,async()=>{
        const name=$("#new-category").value.trim();
        if(!name)throw Error("请输入分类名");
        await changeLibrary({action:"create_category",name},"已新建分类",{showCategories:true});
    }));
    $("#new-category").onkeydown=e=>{if(e.key==="Enter"&&!e.isComposing)$("#add-category").click();};
    document.querySelectorAll("[data-go-category]").forEach(b=>b.onclick=()=>{
        closeModal();picked().clear();libraryView=freshLibrary();
        libraryView.category=b.dataset.goCategory;syncLibraryRoute();renderLibrary();
    });
    bindGroupEdits("category",libraryIndex.categories);
}
function editGroup(kind,group,remove=false){
    const isCat=kind==="category",label=isCat?"分类":"合集";
    const title=(remove?"删除":"重命名")+label;
    modal(title,`<div class="lib-form">${remove?`<p>确认删除「${esc(group.name)}」吗？</p>
        <p>${isCat?"相关"+catalog.noun+"（包括回收站内的记录）将变为未分类。":"只解除该合集的成员关系。"}所有资料及原有蒸馏任务都会保留。</p>`:
        `<label for="group-name">${label}名称</label><input id="group-name" maxlength="80" value="${esc(group.name)}">`}</div>
        ${libSubmit("save-group",remove?"删除"+label:"保存",remove)}`);
    onLibSubmit("save-group",async()=>{
        const body={action:(remove?"delete_":"rename_")+kind,[kind+"_id"]:group.id};
        if(!remove)body.name=$("#group-name").value.trim();
        await changeLibrary(body,remove?"已删除"+label+"，"+catalog.noun+"保留":"名称已更新",{showCategories:isCat});
    });
}
function bindGroupEdits(kind,groups){
    for(const op of ["rename","delete"]){
        const attr=`data-${op}-${kind}`;
        document.querySelectorAll("["+attr+"]").forEach(b=>b.onclick=()=>{
            editGroup(kind,groups.find(g=>g.id===Number(b.getAttribute(attr))),op==="delete");
        });
    }
}
function collectionsHtml(){
    const groups=libraryIndex.collections;
    return `<div class="lib-info">${taskMode()?"按项目或主题把任务放在一起。每项任务保留自己的证据、结果和审核进度。":"合集可以跨分类整理资料。打开合集后，选择其中几份或全部合并为一个蒸馏任务。"}</div>
        <div class="lib-groups">${groups.map(group=>{
            const live=group[catalog.ids].map(id=>itemIndex.get(id)).filter(s=>s&&!s.trashed_at);
            const pending=live.filter(s=>s.status==="WAITING_INPUT").length;
            const removed=group[catalog.ids].length-live.length;
            return `<article><span class="lib-icon">${libIcon("collections")}</span>
            <div><button class="row-link" data-collection="${group.id}">${esc(group.name)}</button>
            <small>${countLabel(live.length)}${pending?" · "+pending+" "+catalog.unit+"待补证据":""}${removed?" · "+removed+" "+catalog.unit+"在回收站":""}</small></div>
            <div class="group-controls"><button data-rename-collection="${group.id}">重命名</button><button data-delete-collection="${group.id}" class="danger">删除合集</button></div></article>`;
        }).join("")||'<div class="lib-empty"><strong>还没有'+catalog.noun+'合集</strong>勾选同一主题的'+catalog.noun+'，点击「加入合集」即可新建。</div>'}</div>
        <button id="choose-members">${libIcon("plus")}去选择${catalog.noun}</button>`;
}
function bindCollections(){
    $("#choose-members").onclick=()=>changeScope("all");
    document.querySelectorAll("[data-collection]").forEach(b=>b.onclick=()=>changeScope("collections",+b.dataset.collection));
    bindGroupEdits("collection",libraryIndex.collections);
}
function removeFromCollection(items){
    const group=currentCollection();
    modal("移出合集",`<p>从「${esc(group.name)}」移出 ${countLabel(items.length)}？原资料、其他合集和任务均保留。</p>${nameList(items)}${libSubmit("confirm-detach","移出合集")}`);
    onLibSubmit("confirm-detach",()=>changeLibrary({action:"remove_from_collection",collection_id:group.id,...memberIds(items)},"已移出合集"));
}
function removalList(items){
    const visible=new Set(libraryRows(allItems(),libraryView).map(s=>s.id));
    const outside=items.filter(s=>!visible.has(s.id)).length;
    return `${outside?`<p class="purge-warning">包含当前筛选结果之外的 ${countLabel(outside)}，请核对清单。</p>`:""}
        <ul class="folder-list">${items.map(s=>`<li><span>${esc(s.title)}</span><small>编号 ${s.id}${taskMode()?` · ${esc(labels[s.displayStatus]||s.status)} · ${s.source_count} 份资料`:s.task_count?` · ${s.task_count} 项任务引用`:""}</small></li>`).join("")}</ul>`;
}
function trashItems(items){
    const referenced=items.filter(s=>s.task_count).length;
    const note=taskMode()?"任务和关联的能力资产将暂时隐藏。还原后可继续处理，原资料和导出文件保留。":
        `${referenced?`其中 ${referenced} 份已被任务引用。`:""}原件和历史任务的证据都会保留，可随时还原。回收站内的资料不能用于新任务。`;
    modal("移入回收站",`<p>将 ${countLabel(items.length)}移入回收站？</p>
        <div class="notice warn">${note}</div>${removalList(items)}
        ${libSubmit("confirm-trash","移入回收站",true)}`);
    onLibSubmit("confirm-trash",()=>changeLibrary({action:"trash",...memberIds(items)},`已移入回收站 · ${countLabel(items.length)}`));
}
function restoreItems(items){
    return changeLibrary({action:"restore",...memberIds(items)},`已还原 ${countLabel(items.length)}`).catch(e=>toast(e.message,true));
}
function purgeItems(items){
    const tasks=new Set(items.flatMap(s=>s.task_ids||[]));
    const warning=taskMode()?"任务、结果版本、能力资产、审核和试用记录将永久删除，无法还原。仅由这些任务保留的已删资料证据也将清除。":
        `将清除资料记录、库内文件副本及识别缓存，无法还原。${tasks.size?`涉及 ${tasks.size} 项任务，已锁定的证据会保留。`:""}`;
    const keep=taskMode()?"保留资料库中的原资料、其他任务、已导出的文件、交接文件及备份。":
        `不会删除电脑上的源文件、已有导出文件或备份。${tasks.size?"如有未回填的交接草稿，请先回填，删除后需重新交接或手动导入。":""}`;
    modal("永久删除"+catalog.noun,`<div class="lib-form purge-form">
        <strong>确认永久删除以下 ${countLabel(items.length)}？</strong>
        ${removalList(items)}
        <div class="notice warn">${warning}</div>
        <p class="hint">${keep}</p>
        <label for="purge-confirmation">输入「永久删除」确认</label>
        <input id="purge-confirmation" type="text" autocomplete="off" placeholder="永久删除" spellcheck="false">
        ${libSubmit("confirm-purge",`永久删除 ${items.length} ${catalog.unit}`,true)}
    </div>`);
    const input=$("#purge-confirmation"),button=$("#confirm-purge");
    button.disabled=true;
    input.oninput=()=>{button.disabled=input.value.trim()!=="永久删除";};
    onLibSubmit("confirm-purge",async()=>{
        const confirm=input.value.trim();
        if(confirm!=="永久删除")throw Error("请输入「永久删除」确认本次操作");
        input.disabled=true;
        try{
            await changeLibrary({action:"purge",...memberIds(items),confirm},result=>result.cleanup_pending?
                "记录已永久删除。部分库内文件清理失败，请检查文件权限后重启工作台重试。":
                `已永久删除 ${countLabel(result.count)}`);
        }finally{input.disabled=false;}
    });
    input.focus();
}
function itemMenu(s){
    modal("管理"+catalog.noun,`<div class="lib-menu"><strong>${esc(s.title)}</strong>
        <p class="hint">${esc(categoryNames.get(s.category_id)||"未分类")} · ${taskMode()?`${s.source_count} 份资料 · ${esc(labels[s.displayStatus]||s.status)}`:`${s.task_count} 项任务引用`}</p>
        ${s.collection_ids.length?`<p>所属合集　${esc(s.collection_ids.map(i=>collectionNames.get(i)).join("、"))}</p>`:""}
        <button id="one-category">${libIcon("category")}设置分类</button>
        <button id="one-group">${libIcon("collections")}加入合集</button>
        ${currentCollection()?'<button id="one-detach">移出当前合集</button>':""}
        <button id="one-trash" class="danger">${libIcon("trash")}移入回收站</button></div>`);
    $("#one-category").onclick=forCurrentLibrary(()=>assignGroup("category",[s]));
    $("#one-group").onclick=forCurrentLibrary(()=>assignGroup("collection",[s]));
    if(currentCollection())$("#one-detach").onclick=forCurrentLibrary(()=>removeFromCollection([s]));
    $("#one-trash").onclick=forCurrentLibrary(()=>trashItems([s]));
}
