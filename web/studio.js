"use strict";

const studioModes={
    knowledge:{
        notes:{label:"知识提炼",icon:"knowledge",output:"核心观点、原文出处、适用条件和反例",
            prompt:"提炼资料中的关键观点，逐条标注依据、适用条件和例外，并给出可以立即尝试的行动。"},
        sop:{label:"实战 SOP",icon:"process",output:"执行步骤、责任人、检查要点和异常处理",
            prompt:"把资料里的方法整理成新人可以照做的 SOP，写清每一步由谁执行、需要什么输入、怎样检查、出错时怎么办。"},
        skill:{label:"Skill 规范",icon:"style",output:"触发条件、输入输出、执行规则和验证样例",
            prompt:"从资料中找出可以反复调用的技能，整理触发条件、输入输出、依赖、操作步骤、检查规则和失败处理，给出验证样例。"},
        agent:{label:"Agent 设计",icon:"decision",output:"角色职责、可用工具、权限边界和人工接管条件",
            prompt:"根据资料设计一个职责明确的 Agent，列出上下游、工具和 Skill、读写权限、决策规则、人工审核点、失败处理和停止条件。"}
    },
    project:{
        plan:{label:"项目规划",icon:"decision",output:"现状差距、复用选型、首版方案、成本风险与验收路线",
            prompt:"例如，帮助客服把退换货记录整理成待核对清单，先判断现有工具能否复用。"},
        A:{label:"只读梳理",icon:"knowledge",output:"现状报告、组件表、业务流程图、调用关系图和证据缺口",
            prompt:"例如，查清一次售后申请从登记到退款经过哪些系统，标出有运行记录的步骤。"},
        B:{label:"对标制作",icon:"style",output:"参考取舍、目标规格、独立制作任务书和验收用例",
            prompt:"例如，参考两个商品页的尺码说明，为自己的品牌设计一套原创选码流程。"},
        C:{label:"先查再改",icon:"process",output:"改前基线、差异清单、改造任务书、回归用例与恢复步骤",
            prompt:"例如，保留当前订单号与审批规则，减少仓库在退货流程中的重复登记。"}
    }
};
const studioFields=[
    ["audience","使用者与场景","谁在什么时候使用？"],
    ["context","项目现状","已有系统、项目路径或当前做法"],
    ["keep","必须保留","沿用的流程、数据或规则"],
    ["change","希望改进","希望新增或优化的部分"],
    ["exclude","明确排除","不做什么、不可改动哪些内容"],
    ["environment","环境与限制","平台、权限、时间或预算限制"],
    ["deliverable","交付形式","期望交付的格式、范围和使用方式"]
];

// Drafts stay in this tab. Returning from any import adds to the same selection.
const studioDrafts=new Map();
async function studioImported(kind,sources){
    if(page!==kind)return;
    const ids=sources.map(s=>Number(s.id??s));
    const previews=sources.filter(s=>s.preview_version_id).map(s=>[s.id,s.preview_version_id]);
    const previous=$(".studio");
    if(previous)previous.inert=true;
    try{
        await renderStudio(kind,{source_ids:ids,previews,append:true});
    }finally{
        if(previous)previous.inert=false;
    }
}
async function renderStudio(kind,plan=null){
    const visit=navigationId,project=kind==="project",choices=studioModes[kind];
    const [library,taskLibrary]=await Promise.all([api("/api/library"),api("/api/task-library")]);
    if(page!==kind||visit!==navigationId)return;
    const draft=studioDrafts.get(kind)||{
        mode:project?"plan":"notes",fields:{},questions:{},uses:new Map(),ids:new Set(),previews:new Map()
    };
    studioDrafts.set(kind,draft);
    const sources=library.sources.filter(s=>!s.trashed_at);
    const index=new Map(sources.map(s=>[s.id,s]));
    if(plan?.source_ids){
        if(!plan.append){draft.ids.clear();draft.previews.clear();}
        for(const id of plan.source_ids)draft.ids.add(Number(id));
        for(const [id,version] of plan.previews||[])draft.previews.set(id,version);
    }
    const removed=[...draft.ids].filter(id=>!index.has(id));
    for(const id of removed){draft.ids.delete(id);draft.uses.delete(id);draft.previews.delete(id);}
    const categories=new Map(library.categories.map(c=>[c.id,c.name]));
    const collections=new Map(library.collections.map(c=>[c.id,c.name]));
    const searchable=new Map(sources.map(s=>[s.id,libraryText([
        s.title,categories.get(s.category_id),...s.collection_ids.map(id=>collections.get(id)),
        ...(s.links||[]).map(link=>link.url)
    ].join(" "))]));
    sources.sort((a,b)=>Number(draft.ids.has(b.id))-Number(draft.ids.has(a.id))||b.id-a.id);
    const recent=taskLibrary.tasks.filter(t=>!t.trashed_at&&!t.capability_category&&Boolean(t.project_mode)===project)
        .sort((a,b)=>b.updated_at.localeCompare(a.updated_at)||b.id-a.id).slice(0,4);
    const name=project?"项目":"知识";
    const extra=project?`<label for="studio-acceptance">验收场景 <small>选填</small></label>
        <textarea id="studio-acceptance" data-studio-field="acceptance" maxlength="4000" rows="2"
            placeholder="谁用什么输入，完成哪些操作，应该看到什么结果？"></textarea>
        <details id="studio-fields"><summary>补充使用场景、交付要求与执行边界</summary>
        ${studioFields.map(([key,label,hint])=>`<label for="studio-${key}">${label}</label>
            <textarea id="studio-${key}" rows="2" data-studio-field="${key}" maxlength="4000" placeholder="${hint}"></textarea>`).join("")}
        </details>`:"";
    $("#content").innerHTML=`<section class="studio">
        <div class="studio-modes" role="group" aria-label="${name}蒸馏方向">
        ${Object.entries(choices).map(([id,c])=>`<button data-studio-mode="${id}">${methodIcon(c.icon)}<span>${c.label}</span></button>`).join("")}
        </div>
        <div class="studio-grid">
            <div class="studio-brief">
                <h2 class="part-label"><b>01</b>${project?"描述项目":"明确蒸馏用途"}</h2>
                <label for="studio-title">${project?"项目名称":"任务名称 <small>可自动命名</small>"}</label>
                <input id="studio-title" data-studio-field="title" maxlength="200" placeholder="${project?"例如，售后工单优化":"默认按所选资料命名"}" ${project?"required":""}>
                <label for="studio-purpose">${project?"希望解决什么问题？":"希望怎样使用这些知识？"}</label>
                <textarea id="studio-purpose" ${project?'maxlength="20000"':""} rows="${project?3:5}" required></textarea>
                ${extra}
            </div>
            <div class="studio-picker">
                <div class="studio-row">
                    <h2 class="part-label"><b>02</b>${project?"参考资料":"选择资料"}</h2>
                    <button id="studio-import">${libIcon("plus")}导入资料</button>
                </div>
                <div class="studio-search">${libIcon("search")}<input type="search" id="studio-search"
                    placeholder="搜索资料、分类、合集或域名" aria-label="搜索资料"></div>
                <div class="studio-row studio-counts">
                    <span id="studio-count" role="status"></span>
                    <button id="studio-selected" aria-pressed="false">只看已选</button>
                    <button id="studio-clear">清空选择</button>
                </div>
                <div id="studio-sources"></div>
                <p class="small-note" id="studio-hint"></p>
            </div>
        </div>
        <div class="studio-delivery">
            <div><h2>${project?"预计交付":"提炼重点"}</h2><p id="studio-output"></p>
            <small id="studio-boundary"></small></div>
            <button class="primary" id="studio-submit">创建${name}蒸馏任务 <span aria-hidden="true">→</span></button>
        </div>
        <div id="studio-error" class="error-text" role="alert"></div>
        <div class="studio-history"><h2>最近的${name}蒸馏任务</h2>
        ${recent.map(t=>`<button data-studio-task="${t.id}">
            <strong>${esc(t.title)}</strong>
            <small>${project?esc(choices[t.project_mode]?.label||"项目蒸馏")+" · ":""}${esc(t.updated_at.slice(0,10))}</small>
            ${tag(t.latest_version_status==="REJECTED"?"REJECTED":t.status)}
        </button>`).join("")||`<p class="quiet">创建第一项${name}蒸馏任务后，可在这里继续处理。</p>`}</div>
    </section>`;
    const root=$(".studio"),purpose=$("#studio-purpose"),error=$("#studio-error");
    const search=$("#studio-search"),list=$("#studio-sources"),selected=$("#studio-selected");
    const submit=$("#studio-submit"),titleInput=$("#studio-title");
    if(removed.length)error.textContent=`有 ${removed.length} 份资料已不可用，请重新核对选择。`;
    root.querySelectorAll("[data-studio-field]").forEach(field=>{
        const key=field.dataset.studioField;
        field.value=draft.fields[key]||"";
        field.oninput=()=>draft.fields[key]=field.value;
    });
    if(project){
        $("#studio-fields").open=!!draft.expanded;
        $("#studio-fields").ontoggle=e=>draft.expanded=e.currentTarget.open;
    }
    function choose(mode){
        draft.mode=mode;
        const choice=choices[mode];
        root.querySelectorAll("[data-studio-mode]").forEach(b=>b.setAttribute("aria-pressed",String(b.dataset.studioMode===mode)));
        purpose.placeholder=choice.prompt;
        purpose.value=project?draft.fields.purpose||"":draft.questions[mode]??choice.prompt;
        $("#studio-output").textContent=choice.output;
        $("#studio-boundary").textContent=project?
            (mode==="A"?"仅依据所选资料梳理现状。缺少运行记录的环节会标为待核实。":
            "先生成项目任务包，交给 Codex 分析。创建任务不会改动目标项目或授权上线。"):
            "核对原文并审核后，可导出知识卡片、SOP、Skill 与 Agent 规范。";
    }
    purpose.oninput=()=>{
        if(project)draft.fields.purpose=purpose.value;
        else draft.questions[draft.mode]=purpose.value;
    };
    root.querySelectorAll("[data-studio-mode]").forEach(b=>b.onclick=()=>choose(b.dataset.studioMode));
    choose(draft.mode);

    let onlySelected=false,limit=50;
    const chosen=()=>[...draft.ids].map(id=>index.get(id));
    function updateCount(){
        const n=draft.ids.size,pending=chosen().filter(s=>s.status==="WAITING_INPUT").length;
        $("#studio-count").textContent=`已选 ${n} / ${sources.length} 份`;
        $("#studio-clear").hidden=!n;
        selected.hidden=!n;
        if(!n)onlySelected=false;
        selected.setAttribute("aria-pressed",String(onlySelected));
        selected.textContent=onlySelected?"全部资料":"只看已选";
        $("#studio-hint").textContent=pending?`其中 ${pending} 份待提取文字，可先建任务，证据齐全后再蒸馏。`:
            project&&!n?"没有参考资料时，将把项目需求保存为一份资料，供后续核对。":
            project?"可标注每份资料的参考用途。勾选的资料会合为一项任务。":
            "勾选多份资料可合为一项任务，保留每份原文和出处。";
    }
    function renderSources(){
        updateCount();
        const tokens=libraryText(search.value).split(/\s+/).filter(Boolean);
        const rows=sources.filter(s=>(!onlySelected||draft.ids.has(s.id))&&tokens.every(t=>searchable.get(s.id).includes(t)));
        list.innerHTML=rows.slice(0,limit).map(s=>{
            const checked=draft.ids.has(s.id);
            const version=draft.previews.has(s.id)?"使用本次预览正文":s.segment_count+" 个片段";
            const detail=[mediaNames[s.media_type]||s.kind,categories.get(s.category_id),version].filter(Boolean);
            return `<div class="studio-source">
                <label><input type="checkbox" data-studio-source="${s.id}" ${checked?"checked":""}>
                    <span><strong>${esc(s.title)}</strong><small>${esc(detail.join(" · "))}</small></span>
                    ${tag(s.status)}</label>
                ${project?`<input data-studio-use="${s.id}" aria-label="${esc(s.title)}的参考用途"
                    maxlength="500" placeholder="参考用途，例如只借鉴交接流程" value="${esc(draft.uses.get(s.id))}" ${checked?"":"hidden"}>`:""}
            </div>`;
        }).join("")||`<p class="quiet">${sources.length?"没有匹配资料，请调整搜索或筛选。":"暂无资料，可从文件、文件夹、文本或链接导入。"}</p>`;
        if(rows.length>limit)list.insertAdjacentHTML("beforeend",`<button id="studio-more">显示更多 · 还有 ${rows.length-limit} 份</button>`);
    }
    list.onchange=e=>{
        if(!e.target.matches("[data-studio-source]"))return;
        const id=Number(e.target.dataset.studioSource);
        if(e.target.checked)draft.ids.add(id);else draft.ids.delete(id);
        const unpinned=!e.target.checked&&draft.previews.delete(id);
        if(onlySelected||unpinned)renderSources();
        else{
            if(project)e.target.closest(".studio-source").querySelector("[data-studio-use]").hidden=!e.target.checked;
            updateCount();
        }
        error.textContent="";
    };
    list.oninput=e=>{
        if(e.target.matches("[data-studio-use]"))draft.uses.set(Number(e.target.dataset.studioUse),e.target.value);
    };
    list.onclick=e=>{if(e.target.id==="studio-more"){limit+=50;renderSources();}};
    search.oninput=()=>{limit=50;renderSources();};
    selected.onclick=()=>{onlySelected=!onlySelected;search.value="";limit=50;renderSources();};
    $("#studio-clear").onclick=()=>{draft.ids.clear();draft.previews.clear();renderSources();};
    $("#studio-import").onclick=()=>showImport("file",{studio:kind});
    renderSources();

    async function open(id){
        await navigate("tasks");
        if(page==="tasks"&&$(".library"))await openTask(id);
    }
    root.querySelectorAll("[data-studio-task]").forEach(b=>b.onclick=()=>open(Number(b.dataset.studioTask)));
    submit.onclick=async()=>{
        function missing(field,message){
            error.textContent=message;
            toast(message,true);
            field.focus();
        }
        if(project&&!titleInput.value.trim())return missing(titleInput,"请填写项目名称");
        if(!purpose.value.trim())return missing(purpose,"请填写蒸馏目标");
        if(!project&&!draft.ids.size)return missing(sources.length?search:$("#studio-import"),"请先选择或导入资料");
        const payload={
            title:titleInput.value.trim()||(draft.ids.size===1?chosen()[0].title:`${choices[draft.mode].label} · ${draft.ids.size} 份资料`),
            purpose:purpose.value.trim(),source_ids:[...draft.ids]
        };
        const previews=payload.source_ids.filter(id=>draft.previews.has(id)).map(id=>({source_id:id,version_id:draft.previews.get(id)}));
        if(previews.length)payload.link_previews=previews;
        if(project){
            const fields=Object.fromEntries([...studioFields.map(([key])=>key),"acceptance"].map(key=>[key,$("#studio-"+key).value.trim()]));
            const references=payload.source_ids.map(id=>({source_id:id,use:draft.uses.get(id)?.trim()||""})).filter(ref=>ref.use);
            payload.project={mode:draft.mode,...fields,references};
        }
        const signature=JSON.stringify(payload);
        if(signature!==draft.signature){draft.signature=signature;draft.key=creationKey();}
        error.textContent="";
        submit.disabled=true;
        root.inert=true;
        try{
            const task=await api("/api/tasks",{...payload,creation_key:draft.key});
            if(draft.signature===signature)studioDrafts.delete(kind);
            if(root.isConnected)await open(task.id);
        }catch(e){
            if(root.isConnected){error.textContent=e.message;toast(e.message,true);}
        }finally{
            root.inert=false;
            submit.disabled=false;
        }
    };
}
