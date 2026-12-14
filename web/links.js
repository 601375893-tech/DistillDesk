"use strict";

const linkKinds={article:"网页文章",product:"商品页",video:"视频",audio:"音频"};
const linkMethods={
    web_article:"网页正文",web_product:"商品信息",web_description:"仅视频简介",
    web_transcript:"页面转写",web_subtitles:"带时间码的字幕",web_media:"音视频原件",manual:"人工整理"
};
function linkOrigins(links){
    return `<div class="link-origins">${links.map(item=>{
        if(!/^https?:\/\//i.test(item.url))return "";
        const host=new URL(item.url).hostname, time=new Date(item.fetched_at).toLocaleString("zh-CN",{hour12:false});
        return `<div><span>${esc(linkMethods[item.method]||"链接来源")}</span>
            <a href="${esc(item.url)}" target="_blank" rel="noopener noreferrer" title="${esc(item.url)}">${esc(host)} ↗</a>
            <time datetime="${esc(item.fetched_at)}">${esc(time)}</time></div>`;
    }).join("")}</div>`;
}

function linkForm(preset){
    const root=$("#import-form");
    root.innerHTML=`<div class="link-panel">
        <label for="link-url">网页链接或分享文案</label>
        <textarea id="link-url" rows="2" maxlength="16000" autocomplete="off" spellcheck="false"
            placeholder="粘贴一条文章、商品或视频链接，也可以粘贴平台分享文案"></textarea>
        <div class="link-tool"><p class="hint" id="link-hint">仅访问公开内容，不使用登录信息。先预览，确认后收录。</p>
        <button id="parse-link" class="primary">解析链接</button></div>
        <div id="link-preview"></div>
        <div class="error-text" id="form-error" role="alert"></div>
        <div id="link-actions" class="form-footer" hidden>
            <button id="link-save">仅收录</button>
            <button id="link-task" class="primary">收录并蒸馏</button>
        </div></div>`;
    const input=$("#link-url"),parse=$("#parse-link"),preview=$("#link-preview"),hint=$("#link-hint");
    const actions=$("#link-actions"),error=$("#form-error"),initialHint=hint.textContent;
    const save=$("#link-save"),task=$("#link-task");
    if(preset?.studio){
        task.textContent="收录并选用";
        save.hidden=true;
    }
    let current=null,request=null;
    const active=()=>$("#modal").open&&input.isConnected;
    function invalidate(){
        if(request)request.abort();
        request=null;
        current=null;
        preview.replaceChildren();
        actions.hidden=true;
        error.textContent="";
        hint.textContent=initialHint;
        parse.className="primary";
        parse.disabled=false;
        parse.textContent="解析链接";
    }
    input.oninput=invalidate;
    input.onkeydown=e=>{
        if(e.key==="Enter"&&!e.isComposing&&(e.metaKey||e.ctrlKey)){
            e.preventDefault();parse.click();
        }
    };
    input.focus();

    function draw(p,draft){
        const useMedia=p.has_media&&(!p.text||p.method==="web_description");
        const size=p.length?" · "+formatBytes(p.length):"";
        const method=linkMethods[p.method];
        const label=p.method==="manual"?"补充文字":method;
        const choice=p.has_media?`<label for="link-mode">收录内容</label>
            <select id="link-mode">
                <option value="media" ${useMedia?"selected":""}>${p.method==="web_media"?"下载":"尝试下载"}${p.kind==="audio"?"音频":"视频"}并在本机提取文字${esc(size)}</option>
                <option value="text" ${useMedia?"":"selected"}>${p.text?"仅收录"+esc(label):"自行粘贴文字或转写"}</option>
            </select>`:"";
        preview.innerHTML=`<div class="link-result"><div class="link-meta">
            <span class="tag">${esc(linkKinds[p.kind]||"网页")}</span>
            <span class="link-domain">${esc(new URL(p.url).hostname)}</span>
            <span id="link-evidence"></span>
        </div>
        <label for="link-title">资料名称</label>
        <input id="link-title" maxlength="200" autocomplete="off">
        ${choice}
        <div id="link-editor"><label for="link-text">${esc(p.text?label:"补充原文或转写")}</label>
            <textarea id="link-text" maxlength="500000" rows="6" placeholder="粘贴你有权使用的原文或转写。可保留时间码和说话人，便于回查。"></textarea>
        </div>
        <div id="link-guidance" class="hint" role="status"></div></div>`;
        const title=$("#link-title"),text=$("#link-text"),mode=$("#link-mode");
        title.value=draft?.title??p.title;
        text.value=draft?.text??p.text;
        if(mode&&draft?.mode==="text")mode.value="text";
        function sync(){
            const media=mode?.value==="media";
            const edited=text.value.trim()!==p.text;
            $("#link-editor").hidden=media;
            $("#link-evidence").textContent=media?"本机提取":text.value.trim()?
                (edited?"人工整理 · ":method+" · ")+text.value.trim().length+" 字":"待补充";
            const note=$("#link-guidance");
            note.classList.toggle("attention",!media&&(!p.text||p.method==="web_description"));
            note.textContent=media?"仅下载可直接访问的文件，最大 1 GiB。提取完成后请核对识别结果。":
                [...(p.method==="web_media"?[]:p.warnings),
                 edited&&p.text?"正文已修改，收录时会标为人工整理。":
                 !p.text?"补充后会标为人工整理，并保留来源链接。":
                 !p.warnings.length?"请核对正文。修改后会标为人工整理。":""].join(" ");
            save.disabled=task.disabled=!title.value.trim()||(!media&&!text.value.trim());
        }
        if(mode)mode.onchange=sync;
        title.oninput=text.oninput=sync;
        sync();
        actions.hidden=false;
    }
    parse.onclick=async()=>{
        if(!input.value.trim()){
            error.textContent="请先粘贴链接或分享文案";
            input.focus();return;
        }
        error.textContent="";
        actions.hidden=true;
        const controller=request=new AbortController();
        parse.disabled=true;
        parse.textContent="解析中…";
        hint.textContent="正在读取公开页面和可用字幕…";
        try{
            const result=await uploadApi("/api/links/preview",{url:input.value.trim()},controller.signal);
            if(!active()||request!==controller)return;
            const draft=current?{
                title:$("#link-title").value!==current.title?$("#link-title").value:null,
                text:$("#link-text").value!==current.text?$("#link-text").value:null,
                mode:$("#link-mode")?.value||"text"
            }:null;
            draw(result,draft);
            current=result;
            parse.className="";
            hint.textContent=draft?.text!=null||draft?.title!=null?
                "已保留你的修改，请核对后收录。":"确认后才会收录，预览保留 15 分钟。";
        }catch(e){
            if(!active()||request!==controller)return;
            error.textContent=e.message;
            hint.textContent=initialHint;
            actions.hidden=!current;
        }finally{
            if(request===controller){
                request=null;
                parse.disabled=false;
                parse.textContent=current?"重新解析":"解析链接";
            }
        }
    };
    async function submit(createTask){
        if(!active()||!current||savingLink)return;
        const mode=$("#link-mode")?.value||"text";
        const data={token:current.token,mode,title:$("#link-title").value,text:mode==="text"?$("#link-text").value:""};
        const controls=[...document.querySelectorAll("#modal button, #modal textarea, #modal input, #modal select")].filter(el=>!el.disabled);
        savingLink=true;
        controls.forEach(el=>el.disabled=true);
        error.textContent="";
        const button=createTask?task:save,caption=button.textContent;
        button.textContent=mode==="media"?"正在下载…":"正在收录…";
        let source;
        try{
            source=await api("/api/import/link",data);
        }catch(e){
            error.textContent=e.message;
            error.scrollIntoView({block:"nearest"});
            return;
        }finally{
            savingLink=false;
            button.textContent=caption;
            controls.forEach(el=>el.disabled=false);
        }
        closeModal();
        toast(source.restored_from_trash?"已还原原资料并记录链接":source.status==="WAITING_INPUT"?"已收录，正在本机提取文字":"已收录并保留来源链接");
        if(preset?.studio){
            if(mode==="text"&&!source.preview_version_id){
                const draft=studioDrafts.get(preset.studio);
                draft?.ids.delete(source.id);
                draft?.previews.delete(source.id);
                await studioImported(preset.studio,[]);
                toast("已有同一原件，未找到与预览一致的文字版本。暂未选用，请先到资料库核对。",true);
                return;
            }
            await studioImported(preset.studio,[source]);
            return;
        }
        await navigate("sources",preset);
        if(page!=="sources")return;
        await openSource(source.id);
        if(createTask&&page==="sources"&&currentSource?.id===source.id&&!$("#modal").open){
            if(mode==="text"&&!source.preview_version_id){
                toast("资料库已有同一原件，当前证据与预览不同。请核对下方文字再创建任务。",true);
                return;
            }
            showCreateTask(currentSource,source.preview_version_id);
        }
    }
    save.onclick=()=>submit(false);
    task.onclick=()=>submit(true);
}
