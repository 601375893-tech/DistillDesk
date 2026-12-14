"use strict";

// Keep unfinished questions in this tab only, one per business scenario.
const questionsByCategory = new Map();
let lastCategory = "";
const verdictLabel = {pass:"本次通过",fail:"本次未通过",inconclusive:"待确认"};
const canTrial = status => status==="APPROVED" || status==="EXPORTED";
const methodIcons = {
    process:"M3 4h7v5H3z M14 15h7v5h-7z M6.5 9v8.5H14 M12 16l2 1.5-2 1.5",
    judgment:"M12 2v20 M4 6h16 M6 6l-4 9a5 5 0 0 0 8 0L6 6 M18 6l-4 9a5 5 0 0 0 8 0L18 6 M8 22h8",
    knowledge:"M3 4q5-2 9 1 4-3 9-1v15q-5-2-9 1-4-3-9-1z M12 5v15",
    experience:"M4 13a8 8 0 1 0 2-6L3 10m0-6v6h6 M12 8v5l3 2",
    decision:"M12 3l4 4-4 4-4-4z M12 11v3 M5 18v-4h14v4 M3 18h4v4H3z M17 18h4v4h-4z",
    failure:"M12 3 2 21h20z M12 10v4 M12 17v.5",
    user_model:"M15 8a4 4 0 1 1-8 0 4 4 0 1 1 8 0 M3 21a8 7 0 0 1 16 0 M18 6q5 3 0 6 M19 15q3 1 3 5",
    style:"M3 4h18v16H3z M3 16l6-6 6 6 3-3 3 3 M16 8h.1"
};
function methodIcon(key){
    return `<svg viewBox="0 0 24 24" aria-hidden="true" width="22" height="22" fill="none" stroke="currentColor" stroke-linecap="round" stroke-linejoin="round" stroke-width="1.55"><path d="${methodIcons[key]||methodIcons.knowledge}"/></svg>`;
}
function layerMark(level){
    return `<svg viewBox="0 0 160 105" aria-hidden="true" class="layers">
        <path d="M8 53 80 18l72 35-72 35Z M80 4v96 M7 39l73 36 73-36" fill="none" stroke="#aacbc4" stroke-dasharray="2 4"/>
        ${[4,3,2,1].map(i=>`<g transform="translate(0 ${(i-1)*14})">
          <path d="M26 30 80 4l54 26v5L80 61 26 35Z" fill="${level==="L"+i?"#155c54":"#b6d5cd"}"/>
          <path d="M26 30 80 4l54 26-54 26Z" stroke="${level==="L"+i?"#1e7669":"#7faea4"}" fill="${level==="L"+i?"#248373":"#edf7f3"}"/>
          <path d="M45 30 80 13l35 17-35 17Z" stroke="${level==="L"+i?"#9ed1bd":"#b2d1ca"}" fill="none"/>
        </g>`).join("")}
        <circle cx="80" cy="30" r="4" fill="#c29451" stroke="#fff" stroke-width="1.5"/>
    </svg>`;
}
async function renderEnterprise(){
    if(!capabilityCategories.length)await loadCategories();
    if(page!=="enterprise")return;
    const levels=new Map(capabilityCategories.map(c=>[c.level,c.level_label]));
    const initial=categoryById(lastCategory)||capabilityCategories[0];
    $("#content").innerHTML=`<section class="designer">
        <div class="levels" role="group" aria-label="能力层级">${[...levels].map(([id,label])=>`<button data-level="${esc(id)}"><span>${esc(id)}</span>${esc(label)}</button>`).join("")}</div>
        <div class="builder">
          <div class="scenarios"><div class="part-label"><b>01</b> 选择业务场景</div>
            <select id="enterprise-category" aria-label="全部能力类别" hidden>${categoryOptions(false)}</select>
            <div id="scenario-list"></div>
          </div>
          <div class="brief">
            <div id="brief-head"></div>
            <label class="part-label" for="enterprise-purpose"><b>02</b> 写下要解决的问题</label>
            <textarea id="enterprise-purpose" rows="2" placeholder="具体到哪个岗位、什么场景、需要做什么判断？"></textarea>
            <div id="brief-facts"></div>
            <div class="brief-actions"><button class="primary" id="enterprise-sources">选择已有资料 <span aria-hidden="true">→</span></button><button id="enterprise-folder">导入文件夹</button></div>
            <p class="small-note">同一文件夹合并为一个任务，每份资料都保留出处。</p>
          </div>
        </div>
        <div id="full-method"></div>
    </section>`;
    const select=$("#enterprise-category"),purpose=$("#enterprise-purpose");
    function choose(c){
        lastCategory=select.value=c.id;
        purpose.value=questionsByCategory.get(c.id)??c.example;
        document.querySelectorAll("[data-level]").forEach(button=>button.setAttribute("aria-pressed",String(button.dataset.level===c.level)));
        const list=$("#scenario-list");
        if(list.dataset.level!==c.level){
            list.dataset.level=c.level;
            list.innerHTML=capabilityCategories.filter(o=>o.level===c.level).map(o=>`<button class="scenario" data-choice="${esc(o.id)}">
                ${methodIcon(o.method)}<span><strong>${esc(o.name)}</strong><small>${esc(o.example)}</small></span><span aria-hidden="true">›</span>
            </button>`).join("");
            list.querySelectorAll("[data-choice]").forEach(b=>b.onclick=()=>choose(categoryById(b.dataset.choice)));
        }
        list.querySelectorAll("[data-choice]").forEach(b=>b.setAttribute("aria-pressed",String(b.dataset.choice===c.id)));
        $("#brief-head").innerHTML=`<div><small>参考岗位　${esc(c.roles)} · ${esc(c.method_label)}蒸馏</small><h2>${esc(c.name)}</h2></div>${layerMark(c.level)}`;
        $("#brief-facts").innerHTML=`<dl class="brief-rows">${[["准备资料",c.inputs],["预期产出",c.output],["如何验证",c.validation]].map(([label,value])=>`<div><dt>${label}</dt><dd>${esc(value)}</dd></div>`).join("")}</dl>`;
        $("#full-method").innerHTML=`<details class="expert"><summary>怎么问出关键经验？</summary><p>${esc(c.matrix["隐性经验提取方法"])}</p><p>${esc(c.matrix["资料采集方法"])}</p></details>${matrixHtml(c.matrix)}`;
    }
    document.querySelectorAll("[data-level]").forEach(b=>b.onclick=()=>{
        if(categoryById(lastCategory).level!==b.dataset.level)choose(capabilityCategories.find(c=>c.level===b.dataset.level));
    });
    select.onchange=()=>choose(categoryById(select.value));
    purpose.oninput=()=>questionsByCategory.set(select.value,purpose.value);
    choose(initial);
    const plan=()=>({category:select.value,purpose:purpose.value.trim()||categoryById(select.value).example});
    $("#enterprise-sources").onclick=()=>navigate("sources",plan());
    $("#enterprise-folder").onclick=()=>showImport("folder",plan());
}

function qualityHtml(q){
    if(!q)return "";
    const warnings=q.findings.filter(f=>f.level==="warning").length;
    return `<section class="quality">
        <h3>${q.asset_count?"证据核查":"蒸馏前检查"}</h3>
        ${q.asset_count?`<div class="coverage"><strong>${q.cited_source_count} / ${q.source_count}</strong> 份资料被能力资产引用 · ${q.asset_count} 项能力 · ${warnings} 项自动提醒</div>`:""}
        ${q.findings.map(f=>`<p class="finding ${f.level==="warning"?"attention":""}"><b>${esc(f.title)}</b>　${esc(f.detail)}</p>`).join("")}
        ${q.questions.map(question=>`<p><b>追问</b>　${esc(question)}</p>`).join("")}
        <details><summary>逐份核对来源（${q.source_count}）</summary>
        ${q.sources.map(s=>`<div class="source-audit"><span>${esc(s.title)}</span><span>${s.segments} 个片段${q.asset_count?` · ${s.quotes} 条引文`:""}</span></div>`).join("")}</details>
        <small>自动检查仅核对结构和原文匹配，判断是否合理仍需人工复核。</small>
    </section>`;
}

function showHandoff(t,packet){
    modal("交给 Codex 深度蒸馏",`<p>把下方指令复制到能读取本机项目的 Codex 对话。完成后回到这里，读取结果并核对引文。</p>
        <label for="codex-instruction">任务指令 · ${esc(taskTypeName(t))}</label>
        <textarea id="codex-instruction" rows="6" readonly>${esc(packet.instruction)}</textarea>
        <p class="hint">工作台只在本机准备文件。发送指令前，请确认资料已脱敏且允许交给所选模型。</p>
        <div class="form-footer"><button id="read-handoff">读取本机结果</button><button class="primary" id="copy-instruction">复制指令</button></div>
        <div role="alert" class="error-text" id="form-error"></div>`);
    $("#copy-instruction").onclick=async()=>{
        try{await navigator.clipboard.writeText(packet.instruction);$("#copy-instruction").textContent="已复制";}
        catch{$("#codex-instruction").select();$("#form-error").textContent="已选中指令，请手动复制。";}
    };
    $("#read-handoff").onclick=()=>showResult(t,true);
}

function showResult(t,readLocal=false){
    const localDraft=Boolean(t.capability_category||t.project);
    modal("回填 Codex 蒸馏结果",`${localDraft?`<p class="hint">${esc(taskTypeName(t))} · ${t.version?`将新增版本 V${t.version+1}，保留已有版本。`:t.project?"请核对证据编号、来源和对应模式的交付内容。":"每项能力都需要引用原文。"}</p>
        <button id="read-draft">读取本机结果</button>`:""}
        <label for="result-json">结果 JSON</label>
        <textarea id="result-json" rows="6" spellcheck="false" placeholder="粘贴完整 JSON 或选择下方文件"></textarea>
        <label for="result-file">或选择 JSON 文件</label><input id="result-file" type="file" accept=".json,application/json">
        <div id="result-check"></div><div role="alert" id="form-error" class="error-text"></div>
        <div class="form-footer"><button id="check-result">预检引文</button><button class="primary" id="save-result">校验并提交审核</button></div>`);
    const input=$("#result-json"),display=$("#result-check"),error=$("#form-error");
    const fileInput=$("#result-file"),check=$("#check-result"),save=$("#save-result"),read=$("#read-draft");
    const controls=[input,fileInput,check,save,read].filter(Boolean);
    const guard={expected_version:t.version,expected_status:t.status};
    const visible=()=>input.isConnected&&$("#modal").open;
    const clearCheck=()=>{error.textContent="";display.innerHTML="";};
    input.oninput=()=>{clearCheck();fileInput.value="";save.disabled=false;};
    function parse(){
        try{return JSON.parse(input.value.trim().replace(/^```(?:json)?\s*([\s\S]*?)\s*```$/i,"$1"));}
        catch{throw Error("无法解析 JSON，请检查是否完整，去掉结果前后的说明文字。");}
    }
    async function preview(){
        const data=await api(`/api/tasks/${t.id}/preview`,{result:parse()});
        if(!visible())return;
        if(data.version!==t.version||data.status!==t.status)throw Error("任务已变化，请刷新后核对版本和审核意见。");
        const count=t.project?`${data.evidence_count} 条项目证据`:`${data.card_count} 张知识卡`;
        display.innerHTML=`<p class="notice">结构与引文匹配 · ${esc(count)}，尚未提交</p><p>${esc(data.summary)}</p>${qualityHtml(data.quality)}`;
        save.scrollIntoView({block:"nearest"});
    }
    async function run(action){
        clearCheck();
        controls.forEach(c=>c.disabled=true);
        let failed=false;
        try{await action();}
        catch(err){
            failed=true;
            error.textContent=err.message;
            if(visible())error.scrollIntoView({block:"nearest"});
        }finally{
            controls.forEach(c=>c.disabled=false);
            save.disabled=failed;
        }
    }
    fileInput.onchange=()=>{
        const file=fileInput.files[0];
        if(file)run(async()=>{
            input.value="";
            if(file.size>8*1024*1024)throw Error("结果文件过大，请使用 8 MB 以内的 JSON。");
            input.value=await file.text();
            await preview();
        });
    };
    if(read)read.onclick=()=>run(async()=>{
        fileInput.value="";
        try{
            const data=await api(`/api/tasks/${t.id}/draft`,guard);
            input.value=JSON.stringify(data.result,null,2);
        }catch(err){
            throw Error(err.message+(input.value?" 已保留原输入，请重新预检后再提交。":""));
        }
        await preview();
    });
    check.onclick=()=>run(preview);
    save.onclick=()=>run(async()=>{
        const data=await api(`/api/tasks/${t.id}/result`,{result:parse(),...guard});
        if(visible()){closeModal();await openTask(t.id);}
        toast(`版本 V${data.version} 已核对结构和原文引文，等待人工审核`);
    });
    if(readLocal)read.click();
}

function previousVersions(t){
    const history=t.versions.slice(0,-1).reverse();
    if(!history.length)return "";
    return `<details class="past"><summary>对照历史结果（${history.length} 版）</summary>
        ${history.map(v=>`<details><summary>V${v.version} · ${esc(labels[v.status]||v.status)} · ${esc(v.created_at.slice(0,10))}</summary>
          ${t.project?projectResultHtml(v.result):`<p>${esc(v.result.summary)}</p>`}
          ${(v.result.capability_assets||[]).map(a=>`<h4>${esc(a.title)}</h4>${payloadHtml(a.payload)}<p>适用边界　${esc(a.limitations)}</p>${payloadHtml(a.evidence)}`).join("")}
        </details>`).join("")}</details>`;
}
function enterpriseActions(t){
    const canSubmit=["WAITING_REVIEW","WAITING_RESULT"].includes(t.status);
    return `<div class="actions task-controls">
        ${canSubmit?`<button class="${t.version?"":"primary"}" id="handoff">交给 Codex 深度蒸馏</button>
          <button id="submit-result">${t.status==="WAITING_REVIEW"?"回填修订版":"回填蒸馏结果"}</button>`:""}
        ${t.status==="WAITING_REVIEW"?'<button class="primary" id="review">人工审核</button>':""}
        ${canTrial(t.status)?`<button class="primary" id="export">${t.status==="EXPORTED"?"查看导出文件":t.project?"导出项目资料":"导出知识与能力包"}</button><button id="feedback">记录实践反馈</button>`:""}
        <button id="refresh-task">刷新任务状态</button>
    </div>
    ${t.status!=="WAITING_INPUT"?`<div class="alternate"><a href="/api/tasks/${t.id}/packet" download>下载 Codex 任务包</a><button class="back" id="copy-packet">复制任务包</button></div>`:""}
    ${t.status==="WAITING_RESULT"&&t.reviews.length?`<div class="notice warn">上次退回意见　${esc(t.reviews[t.reviews.length-1].note)}。请修订后重新提交。</div>`:""}
    ${qualityHtml(t.quality)}${previousVersions(t)}`;
}
function bindEnterpriseTask(t){
    if($("#handoff"))$("#handoff").onclick=e=>busy(e.currentTarget,async()=>{
        const packet=await api(`/api/tasks/${t.id}/handoff`,{expected_version:t.version,expected_status:t.status});
        if(currentTask===t)showHandoff(t,packet);
    });
    if(t.project||!t.result)return;
    document.querySelectorAll(".capability-asset").forEach((el,i)=>{
        el.id="asset-"+i;
        const list=t.trials.filter(rec=>rec.asset_index===i&&rec.version===t.version);
        const pane=document.createElement("div");
        pane.className="trial-block";
        pane.innerHTML=`<div class="trial-line"><strong>实践记录 · ${list.length} 次</strong>
          ${canTrial(t.status)?`<button data-trial="${i}">记录本次试用</button>`:"<small>人工批准后可记录试用</small>"}</div>
          ${list.map(r=>`<details><summary>${esc(verdictLabel[r.verdict])} · ${esc(r.reviewer)} · ${esc(r.created_at.slice(0,10))}</summary>
          <p>案例　${esc(r.case_description)}</p><p>结果　${esc(r.observed_result)}</p><p>凭据　${esc(r.evidence_ref)}</p>
          <button data-revisit="${r.id}">基于这次试用再蒸馏</button></details>`).join("")}`;
        el.appendChild(pane);
        pane.querySelectorAll("[data-revisit]").forEach(b=>b.onclick=()=>{
            const rec=list.find(r=>String(r.id)===b.dataset.revisit);
            const question=`复核「${t.result.result.capability_assets[i].title}」的适用条件，找出例外和反例，明确需要保留或修订的判断。`;
            const context=`试用线索（${rec.asset_id}，第 ${rec.id} 条记录，${verdictLabel[rec.verdict]}）\n${rec.case_description}\n实际观察　${rec.observed_result}`;
            navigate("sources",{
                category:t.capability_category,sourceIds:t.source_ids,
                title:("复核 · "+t.result.result.capability_assets[i].title).slice(0,190),
                purpose:`${question}\n${context}\n试用记录仅作线索。请核查原始凭据，未收录的凭据标记为待补证。`
            });
        });
        const button=pane.querySelector("[data-trial]");
        if(button)button.onclick=()=>showTrial(t,i);
    });
}

function showTrial(t,i,afterSave=null){
    const asset=t.result.result.capability_assets[i];
    const key=creationKey();
    modal("记录本次试用",`<strong>${esc(asset.title)} · V${t.version}</strong>
        <p class="hint">用未参与蒸馏的案例复核，记录做了什么、实际发生了什么。单次通过仅代表这个案例。</p>
        <form id="trial-form">
          <label>实际案例与操作<textarea name="case_description" required rows="2" placeholder="当时看到了什么信号？谁做了什么？"></textarea></label>
          <label>观察到的结果<textarea name="observed_result" required rows="2" placeholder="与预期是否一致？记录误判和例外。"></textarea></label>
          <label>证据位置<input name="evidence_ref" required placeholder="脱敏工单号、记录路径或复盘文档页码"></label>
          <div class="trial-pair"><label>复核人<input name="reviewer" required></label>
          <label>本次结论<select name="verdict"><option value="inconclusive">待确认</option><option value="pass">通过</option><option value="fail">未通过</option></select></label></div>
          <div class="error-text" id="form-error" role="alert"></div>
          <div class="form-footer"><button id="save-trial" class="primary" type="submit">保存实践记录</button></div>
        </form>`);
    $("#trial-form").onsubmit=e=>{
        e.preventDefault();
        const fields=Object.fromEntries(new FormData(e.currentTarget));
        busy($("#save-trial"),async()=>{
            await api(`/api/tasks/${t.id}/trial`,{...fields,expected_version:t.version,asset_index:i,creation_key:key});
            closeModal();toast("已保存本次试用，原始结果和审核状态保留");
            if(afterSave){await afterSave();return;}
            await openTask(t.id);$("#asset-"+i)?.scrollIntoView({block:"start"});
        });
    };
}
async function renderAssets(){
    const assets=await api("/api/assets");
    if(page!=="assets")return;
    if(!assets.length){
        $("#content").innerHTML=`<div class="shelf-empty">${layerMark("L2")}<h2>还没有回填的企业能力</h2>
          <p>提交第一份企业任务结果后，可以在这里按场景检索，查看证据和试用记录。</p>
          <button class="primary" id="create-first">设计蒸馏任务</button> <button id="open-tasks">查看已有任务</button></div>`;
        $("#create-first").onclick=()=>navigate("enterprise");
        $("#open-tasks").onclick=()=>navigate("tasks");
        return;
    }
    $("#content").innerHTML=`<div class="toolbar shelf-tools">
        <input id="asset-search" class="search" placeholder="搜索能力、场景、任务或适用边界" aria-label="搜索能力">
        <select id="asset-state" aria-label="筛选审核与实践状态">
          <option value="">全部能力</option><option value="waiting">待审核或修订</option><option value="approved">已批准</option>
          <option value="new">已批准待试用</option><option value="fail">最近未通过</option><option value="inconclusive">最近待确认</option><option value="pass">最近通过</option>
        </select></div><div id="asset-results"></div>`;
    function update(){
        const q=$("#asset-search").value.trim().toLowerCase(), f=$("#asset-state").value;
        const rows=assets.filter(a=>{
            const ok=canTrial(a.status);
            const states=ok?["approved",a.last_verdict||"new"]:["waiting"];
            return (!f||states.includes(f))&&[a.title,a.task_title,a.limitations,a.asset_id,categoryTitle(a.capability_category)].join(" ").toLowerCase().includes(q);
        });
        $("#asset-results").innerHTML=`<p class="hint">共 ${rows.length} 项 · 按任务最新版本展示，已批准的能力可登记实际案例。</p>${rows.map((a,n)=>`<article class="shelf-row">
            <div><span class="capability-label">${esc(categoryTitle(a.capability_category))} · ${esc(a.asset_id)}</span>
            <h3><button class="row-link" data-open="${n}">${esc(a.title)}</button></h3>
            <p>${esc(a.limitations)}</p><small>${esc(a.task_title)} · ${a.evidence_count} 条引文 · ${a.trial_count} 次试用 ${esc(verdictLabel[a.last_verdict]||"")}</small></div>
            <div>${a.status==="WAITING_RESULT"?'<span class="tag warn">已退回</span>':tag(a.status)}${canTrial(a.status)?`<button data-trial="${n}">记录试用</button>`:""}</div>
        </article>`).join("")||"<p>没有匹配的能力，请更换关键词或筛选条件。</p>"}`;
        document.querySelectorAll("[data-open]").forEach(b=>b.onclick=async()=>{
            const a=rows[Number(b.dataset.open)];
            await openTask(a.task_id);
            if(currentTask?.id===a.task_id&&currentTask.version===a.version)$("#asset-"+a.asset_index)?.scrollIntoView();
        });
        document.querySelectorAll("[data-trial]").forEach(b=>b.onclick=()=>busy(b,async()=>{
            const a=rows[Number(b.dataset.trial)];
            const t=await api("/api/tasks/"+a.task_id);
            if(t.version!==a.version)throw Error("版本已变化，请刷新能力库。");
            if(page!=="assets")return;
            showTrial(t,a.asset_index,async()=>{
                const refreshed=await api("/api/assets");
                if(page==="assets"&&$("#asset-results")){
                    assets.splice(0,assets.length,...refreshed);update();
                }
            });
        }));
    }
    $("#asset-search").oninput=update;$("#asset-state").onchange=update;update();
}
