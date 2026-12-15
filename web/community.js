"use strict";

const kitKinds = {knowledge:"知识蒸馏", project:"项目蒸馏", enterprise:"企业能力蒸馏"};
const kitSymbols = {knowledge:"knowledge",project:"decision",enterprise:"process"};

function hasStudioInput(draft){
    return Boolean(draft && (draft.ids.size || draft.previews.size || draft.uses.size ||
        Object.values(draft.fields).some(Boolean) || Object.values(draft.questions).some(Boolean)));
}
function kitCard(item){
    return `<button class="kit-card" data-kit="${esc(item.id)}" data-family="${item.kind}">
        <span class="kit-kicker">${methodIcon(kitSymbols[item.kind])}${kitKinds[item.kind]}<span>${esc(item.industry)}</span></span>
        <strong>${esc(item.title)}</strong>
        <span class="kit-io"><b>资料</b><span>${esc(item.input)}</span><b>产出</b><span>${esc(item.output)}</span></span>
        <span class="kit-foot"><span>查看模板与 Skill</span><span aria-hidden="true">↗</span></span>
    </button>`;
}

function renderCommunity(items){
    const field=items.find(item=>item.real);
    const samples=items.filter(item=>!item.real && item.track==="general");
    const skillCount=new Set([...Object.keys(kitKinds).map(k=>"distilldesk-"+k), ...samples.map(k=>k.skill)]).size;
    const materials=[...new Set(samples.flatMap(item=>item.materials.split("、")).filter(Boolean))];
    $("#content").innerHTML=`<section class="kits">
        <div class="kit-search">
            <select id="kit-material" aria-label="我手头的资料"><option value="">全部资料类型</option>${materials.map(m=>`<option>${esc(m)}</option>`).join("")}</select>
            <input id="kit-query" type="search" aria-label="搜索模板与 Skill" placeholder="搜资料或目标，如录音、SOP、验收">
            <button id="kit-reset">重置</button>
        </div>
        <div class="kit-bar">
            <div class="kit-tabs" role="group" aria-label="筛选蒸馏类型">
                ${Object.entries({all:"全部",...kitKinds}).map(([key,label])=>`<button data-kind="${key}" aria-pressed="${key==="all"}">${label}</button>`).join("")}
            </div><span id="kit-count" role="status"></span>
        </div>
        <p id="kit-empty" hidden>没找到合适的模板。试试缩短关键词或重置筛选，也可以用下方的通用 Skill。</p>
        <section class="kit-group" data-section="general">
            <div class="kit-heading"><h2>通用任务</h2><span>从一本书、一段对话或一组产品截图开始。</span></div>
            <div class="kit-grid">${samples.map(kitCard).join("")}</div>
        </section>
        <section class="kit-tools">
            <div><h2>Skill 资源包 · ${skillCount} 套</h2><p>按任务单独下载，或一次保存全部。解压后先阅读 SKILL.md。</p>
            <div class="kit-basics">${Object.entries(kitKinds).map(([key,label])=>`<a href="/api/community/skills/distilldesk-${key}" download>${label}通用版 ↓</a>`).join("")}</div></div>
            <a class="button-link" href="/api/community/skills" download>下载全部 Skill ↓</a></section>
        <section class="field-story">
            <div><span class="field-label">实测案例　/　开源项目</span>
            <h2>下载的发布包，和源码一致吗？</h2>
            <p>用 DistillDesk v0.8.0 的发布记录、校验值和文件清单，整理出一份可复查的发布流程。</p>
            <button id="field-case">查看实测案例 <span aria-hidden="true">→</span></button></div>
            <div class="field-proof" aria-hidden="true">
                <div class="field-sheet"><i></i><i></i><i></i><i></i></div>
                <div class="field-slip"><span>文件比对</span><strong>108 <small>/ 108</small></strong><span>路径与内容一致</span></div>
            </div>
        </section>
    </section>`;
    $("#field-case").onclick=()=>openKit(field);
    const tabs=document.querySelectorAll(".kit-tabs button");
    const query=$("#kit-query"),material=$("#kit-material");
    const byId=new Map(samples.map(item=>[item.id,item]));
    const cards=Array.from(document.querySelectorAll(".kit-card"),card=>{
        const item=byId.get(card.dataset.kit);
        card.onclick=()=>openKit(item);
        const mode=studioModes[item.kind]?.[item.direction||item.mode]?.label;
        const index=[item.input,item.output,item.title,item.industry,item.summary,item.skill,item.materials,item.keywords,mode,kitKinds[item.kind]].join(" ").toLowerCase();
        return {card,item,index};
    });
    function update(kind=$('.kit-tabs [aria-pressed=true]').dataset.kind){
        const terms=query.value.trim().toLowerCase().split(/\s+/).filter(Boolean);
        for(const tab of tabs)tab.setAttribute("aria-pressed",String(tab.dataset.kind===kind));
        let count=0;
        for(const {card,item,index} of cards){
            card.hidden=!(kind==="all"||item.kind===kind)||
                (material.value&&!item.materials.split("、").includes(material.value))||
                !terms.every(term=>index.includes(term));
            if(!card.hidden)count++;
        }
        $(".kit-group").hidden=count===0;
        $("#kit-count").textContent=`${count} 个模板`;
        $("#kit-empty").hidden=count>0;
    }
    for(const tab of tabs)tab.onclick=()=>update(tab.dataset.kind);
    query.oninput=material.onchange=()=>update();
    $("#kit-reset").onclick=()=>{query.value=material.value="";update("all");};
    update();
}

async function copyKitText(field,button){
    try{
        await navigator.clipboard.writeText(field.value);
    }catch{
        field.focus();
        field.select();
        if(!document.execCommand("copy")){
            button.textContent="已选中，请手动复制";
            return;
        }
    }
    const label=button.dataset.original||(button.dataset.original=button.textContent);
    button.textContent="已复制";
    setTimeout(()=>{button.textContent=label;},1600);
}

function openKit(item){
    const skill=item.skill||"distilldesk-knowledge";
    const call=item.try_prompt||"请用 $distilldesk-knowledge 按所附任务包复核发布记录，区分文件比对和运行测试，逐字引用并返回 JSON。";
    modal(item.title,`<section class="kit-dialog">
        <div class="kit-kicker">${esc(item.industry)}　/　${kitKinds[item.kind]}　/　${item.real?"实测记录":"虚构练习"}</div>
        <p>${esc(item.summary)}</p>
        <details><summary>查看案例原文</summary><pre>${esc(item.source_text)}</pre></details>
        <div class="kit-line"><label for="kit-text">任务模板 <small>可直接编辑</small></label><button id="kit-copy">复制模板</button></div>
        <textarea id="kit-text" rows="4" maxlength="20000">${esc(item.template)}</textarea>
        <div class="kit-reuse">
            <div class="kit-line"><label for="kit-call">配套 Skill</label>
            <a id="kit-download" href="/api/community/skills/${encodeURIComponent(skill)}" download>下载此 Skill ↓</a></div>
            <textarea id="kit-call" rows="3" readonly>${esc(call)}</textarea>
            <div class="kit-line"><small>安装后，在新会话里附上已脱敏的任务包。</small><button id="kit-copy-call">复制调用语</button></div>
            <details><summary>怎样安装和回填？</summary>
            <p>解压后阅读 SKILL.md，将 ${esc(skill)} 整个文件夹复制到 ~/.codex/skills/，保留已有同名版本。用自己的资料创建任务，下载任务包，再用上面的调用语交给 Codex。把返回的 JSON 放回原任务预检，核对引文后审核。</p></details>
        </div>
        <p class="kit-review"><strong>复核要点</strong>　${esc(item.review)}</p>
        <p class="small-note">打开案例会在当前库加入示例和待审任务，重复打开沿用原任务。套用模板只填入问题和方向，资料由你选择。</p>
        <div id="form-error" class="error-text" role="alert"></div>
        <div class="form-footer"><button id="kit-example">打开案例任务</button><button class="primary" id="kit-apply">用我的资料套用</button></div>
    </section>`);
    for(const [id,target] of [["#kit-copy","#kit-text"],["#kit-copy-call","#kit-call"]]){
        const button=$(id);
        button.onclick=()=>busy(button,()=>copyKitText($(target),button));
    }
    const example=$("#kit-example"),apply=$("#kit-apply");
    example.onclick=()=>busy(example,async()=>{
        apply.disabled=true;
        try{
            const task=await api("/api/community",{id:item.id});
            if(!example.isConnected||!$("#modal").open)return;
            closeModal();
            await navigate("tasks");
            if(page==="tasks")await openTask(task.id);
            window.scrollTo(0,0);
        }finally{apply.disabled=false;}
    });
    apply.onclick=()=>busy(apply,async()=>{
        const prompt=$("#kit-text").value.trim();
        if(!prompt)throw Error("先填写希望解决的问题。");
        const draft=studioDrafts.get(item.kind);
        const mode=item.kind==="project"?item.mode:(item.direction||"sop");
        if(item.kind==="enterprise"){
            const original=questionsByCategory.get(item.category);
            if(original&&original!==prompt&&!window.confirm("当前场景已有未提交的问题。确定用模板替换吗？取消会保留原问题。"))return;
        }else if(hasStudioInput(draft)){
            const intro=`当前草稿已选 ${draft.ids.size} 份资料。将替换问题，并沿用已选资料、名称及其他已填写的要求。`;
            if(!window.confirm(intro+"确认沿用吗？取消将保留原草稿。"))return;
        }
        await navigate(item.kind);
        if(page!==item.kind)return;
        const isCompany=item.kind==="enterprise";
        if(isCompany){
            const picker=$("#enterprise-category");
            picker.value=item.category;
            picker.dispatchEvent(new Event("change"));
        }else{
            const choice=document.querySelector(`[data-studio-mode="${CSS.escape(mode)}"]`);
            if(!choice)throw Error("模板方向暂不可用");
            choice.click();
        }
        const purpose=$(isCompany?"#enterprise-purpose":"#studio-purpose");
        purpose.value=prompt;
        purpose.dispatchEvent(new Event("input"));
        purpose.focus();
        toast("已填入模板，请核对问题和所选资料后再创建任务。");
    });
}
