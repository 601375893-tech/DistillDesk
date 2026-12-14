"use strict";

// Render only validated project.v1 fields. Never run code or diagrams supplied by a result.
function projectResultHtml(result){
    if(!result)return "";
    const r=result;
    const evidence=new Map(r.evidence.map(item=>[item.id,item]));
    const cite=item=>`<a href="#evidence-${esc(item.segment_id)}" data-evidence="${esc(item.segment_id)}" data-quote="${esc(item.quote)}">${esc(item.id)} · 片段 ${esc(item.segment_id)}</a>`;
    const refs=ids=>`<div class="pr-cites">${ids.map(id=>evidence.has(id)?cite(evidence.get(id)):esc(id)).join("")}</div>`;
    const fields=rows=>`<dl class="pr-fields">${rows.map(([label,value])=>
        `<div><dt>${label}</dt><dd>${esc(value)}</dd></div>`).join("")}</dl>`;
    const section=(name,body,open=false)=>`<details class="pr-section" ${open?"open":""}><summary>${name}</summary>${body}</details>`;
    const parts=[
        `<div class="pr-intro"><h3>项目蒸馏结果</h3><p>${esc(r.summary)}</p>
            ${fields([["建议",r.recommendation],["待核实",r.gaps]])}</div>`
    ];
    if(r.mode==="A"||r.mode==="C"){
        parts.push(section("现状与组件 · "+r.components.length,
            `<p>${esc(r.as_is)}</p>`+r.components.map(c=>
                `<article><h4>${esc(c.name)}<span>${esc(c.state)}</span></h4>
                    ${fields([["职责",c.role],["依赖",c.dependency]])}${refs(c.evidence_ids)}</article>`
            ).join(""),r.mode==="A"));
        parts.push(section("调用链 · "+r.nodes.length+" 个节点",
            r.nodes.map((node,index)=>`<article>
                <h4>${index+1}. ${esc(node.name)}</h4>
                ${fields([["执行主体",node.actor],["调用对象",node.target],["输入",node.input],
                    ["操作",node.action],["输出",node.output],["失败处理",node.failure],["交接给",node.next]])}
                ${refs(node.evidence_ids)}</article>`).join("")+
            `<h4>业务流程图 · Mermaid 源码</h4><pre><code>${esc(r.business_flow)}</code></pre>
             <h4>组件调用图 · Mermaid 源码</h4><pre><code>${esc(r.call_graph)}</code></pre>`));
    }
    if(r.mode!=="A"){
        const design=[["目标方案",r.target],["架构与职责",r.architecture],["复用与选型",r.reuse],
                      ["成本估算",r.costs],["风险",r.risks],["路线图",r.roadmap]];
        if(r.mode==="C")design.push(["回退步骤",r.rollback]);
        parts.push(section("目标方案与实施路线",fields(design),true));
        const byRequirement=new Map(r.requirements.map(item=>[item.id,[]]));
        for(const test of r.tests)byRequirement.get(test.requirement_id).push(test);
        parts.push(section(`需求与验收 · ${r.requirements.length} 项需求，${r.tests.length} 条用例`,
            r.requirements.map(req=>`<article><h4>${esc(req.id)}　${esc(req.need)}</h4>
                ${fields([["处理方式",req.decision]])}${refs(req.evidence_ids)}
                ${byRequirement.get(req.id).map(test=>`<div class="pr-test"><h4>${esc(test.id)} · 验收场景<span>${esc(test.status)}</span></h4>
                    ${fields([["操作",test.scenario],["预期",test.expected]])}</div>`).join("")}</article>`).join("")));
        if(r.mode==="B"||r.mode==="C"){
            parts.push(section("独立任务书",`<p class="pr-note">实施需单独授权。请先核对允许改动的范围和验收条件。</p>
                <pre>${esc(r.task_spec)}</pre>`));
        }
    }
    parts.push(section(`证据与原文 · ${r.evidence.length} 条`,r.evidence.map(e=>`<article>
        <h4>${cite(e)}<span>${esc(e.kind)}</span></h4>
        <p>${esc(e.finding)}</p><blockquote>${esc(e.quote)}</blockquote>
        <small>来源 #${esc(e.source_id)} · ${esc(e.locator)}</small></article>`).join("")));
    return `<section class="pr-result" aria-label="项目蒸馏结果">${parts.join("")}</section>`;
}
