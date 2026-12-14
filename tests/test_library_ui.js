const { test } = require("node:test");
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const vm = require("node:vm");

const code = ["library.js","links.js"].map(file=>fs.readFileSync(path.join(__dirname,"..","web",file),"utf8")).join("\n");
function fixture(){
    const ctx=vm.createContext({selectedSources:new Set(),sources:[]});
    vm.runInContext(code+`
        this.filter=(params={})=>libraryRows(libraryIndex.sources,{...freshLibrary(),...params});
        this.load=applySnapshot;
        this.selected=librarySelection;
    `,ctx);
    const sources=[
        {id:1,title:"顾客Ａ工单 10",media_type:"text",task_count:2,category_id:3,collection_ids:[5,6],status:"READY",segment_count:5,created_at:"2026-12-01T16:00:00Z"},
        {id:2,title:"顾客A工单 2",media_type:"image",task_count:0,category_id:null,collection_ids:[5],status:"WAITING_INPUT",segment_count:0,created_at:"2026-12-01T15:59:59Z"},
        {id:3,title:"旧资料",media_type:"audio",task_count:1,category_id:3,collection_ids:[6],status:"READY",trashed_at:"2026-12-02T10:00:00Z",created_at:"2026-12-01T10:00:00Z"},
    ];
    const snapshot={sources,categories:[{id:3,name:"服务标准"}],collections:[{id:5,name:"顾客意见"},{id:6,name:"员工培训"}]};
    ctx.load(snapshot);
    return {ctx,snapshot,ids:params=>Array.from(ctx.filter(params),s=>s.id)};
}
test("搜索可跨分类、资料名称和合集，多条件取交集",()=>{
    const {ids}=fixture();
    assert.deepEqual(ids({search:"顾客a 服务标准 培训",category:"3",usage:"used",status:"READY",type:"text"}),[1]);
    assert.deepEqual(ids({search:"意见",usage:"unused",type:"image",status:"WAITING_INPUT"}),[2]);
    assert.deepEqual(ids({search:"顾客a",type:"audio"}),[]);
});
test("链接可以按域名、来源和内容类型筛选，同时保留原文件类型",()=>{
    const {ctx,snapshot,ids}=fixture();
    snapshot.sources[0].links=[{kind:"product",method:"web_product",url:"https://shop.example.org/item?id=95"}];
    ctx.load(snapshot);
    assert.deepEqual(ids({type:"link",search:"商品页 shop.example.org"}),[1]);
    assert.deepEqual(ids({type:"text",search:"商品信息"}),[1]);
    assert.deepEqual(ids({type:"link",search:"音频"}),[]);
});
test("回收站不混入活动合集和未分类",()=>{
    const {ids}=fixture();
    assert.deepEqual(ids({scope:"collections",collectionId:6}),[1]);
    assert.deepEqual(ids({scope:"uncategorized"}),[2]);
    assert.deepEqual(ids({scope:"trash",search:"员工培训"}),[3]);
});
test("按任务 ID 找回同一批原件，忽略同名资料和无关任务",()=>{
    const {ids,snapshot}=fixture();
    snapshot.sources[0].task_ids=[6,8];
    snapshot.sources[1].task_ids=[];
    snapshot.sources[2].task_ids=[6];
    assert.deepEqual(ids({task:"6"}),[1]);
    assert.deepEqual(ids({task:"6",scope:"trash"}),[3]);
    assert.deepEqual(ids({task:"5"}),[]);
});
test("收录日期为上海时区，含首尾日期",()=>{
    const {ids}=fixture();
    assert.deepEqual(ids({start:"2026-12-02",end:"2026-12-02"}),[1]);
    assert.deepEqual(ids({end:"2026-12-01"}),[2]);
    assert.deepEqual(ids({start:"2026-12-03",end:"2026-12-01"}),[]);
});
test("支持顺序、倒序、按片段数和名称排列，不更改原始顺序",()=>{
    const {ids,snapshot}=fixture();
    assert.deepEqual(ids(),[1,2]);
    assert.deepEqual(ids({order:"oldest"}),[2,1]);
    assert.deepEqual(ids({order:"segments"}),[1,2]);
    snapshot.sources[0].title="顾客A工单 10";
    assert.deepEqual(ids({order:"name"}),[2,1]);
    assert.deepEqual(snapshot.sources.map(s=>s.id),[1,2,3]);
});
test("快照刷新移除已失效的选择，保留可用的选中资料",()=>{
    const {ctx,snapshot}=fixture();
    for(const id of ["1","2","3","999"])ctx.selectedSources.add(id);
    snapshot.sources[1].trashed_at="2026-12-02T15:00:00Z";
    ctx.load(snapshot);
    assert.deepEqual([...ctx.selectedSources],["1"]);
    assert.equal(ctx.selected()[0].id,1);
});

function taskFixture(){
    const ctx=vm.createContext({
        page:"tasks",navigationId:1,selectedSources:new Set(),categoryTitle:id=>id==="R04"?"情境判断":"",
        toast(){},esc:String,modal(){},closeModal(){},labels:{},busy:(_,action)=>action(),writes:[],elements:{},
        api(url,body){ctx.writes.push({url,body});},
        $(key){return ctx.elements[key]??={focus(){}};}
    });
    ctx.data={
        tasks:[
            {id:1,title:"手册",purpose:"收集客户反馈",status:"WAITING_RESULT",latest_version_status:"REJECTED",
                source_count:2,capability_category:"R04",version:1,category_id:1,collection_ids:[1],created_at:"2026-12-01T16:00:00Z"},
            {id:2,title:"另一项",purpose:"交流",status:"WAITING_RESULT",source_count:1,version:0,collection_ids:[],created_at:"2026-12-01T15:59:00Z"},
            {id:3,title:"已回收",purpose:"旧任务",status:"EXPORTED",source_count:1,version:2,collection_ids:[],created_at:"2026-12-01T14:00:00Z",trashed_at:"2026-12-03"}
        ],categories:[{id:1,name:"售后"}],collections:[{id:1,name:"问答",task_ids:[1]}]
    };
    vm.runInContext(code+`
        catalog=taskCatalog;
        applySnapshot(data);
        this.ids=params=>libraryRows(allItems(),{...freshLibrary(),order:"newest",...params}).map(t=>t.id);
        this.openPurge=()=>purgeItems([itemIndex.get(3)]);
        this.switchCatalog=()=>{catalog=sourceCatalog;page="sources";};
    `,ctx);
    return ctx;
}
test("任务综合筛选按类型、来源、能力、创建日期及最新审核状态匹配",()=>{
    const ctx=taskFixture();
    assert.deepEqual([...ctx.ids({type:"enterprise",capability:"R04",usage:"multiple",status:"REJECTED",
        search:"客户 售后 问答 情境判断",start:"2026-12-02"})],[1]);
    assert.deepEqual([...ctx.ids({type:"general",status:"WAITING_RESULT",usage:"single"})],[2]);
    assert.deepEqual([...ctx.ids({scope:"trash"})],[3]);
    assert.deepEqual([...ctx.ids({scope:"uncategorized"})],[2]);
    assert.deepEqual([...ctx.ids({collectionId:1})],[1]);
});
test("项目任务可按模式检索且不混入知识或企业任务",()=>{
    const ctx=taskFixture();
    ctx.data.tasks.push({...ctx.data.tasks[1],id:4,project_mode:"C"});
    vm.runInContext("applySnapshot(data)",ctx);
    assert.deepEqual([...ctx.ids({type:"project",search:"先查再改"})],[4]);
    assert.deepEqual([...ctx.ids({type:"general"})],[2]);
    assert.deepEqual([...ctx.ids({type:"enterprise"})],[1]);
});
test("旧的永久删除确认即使被再次触发也不能提交到另一个列表",async()=>{
    for(const switchPage of [false,true]){
        const ctx=taskFixture();
        ctx.openPurge();
        const button=ctx.elements["#confirm-purge"];
        ctx.elements["#purge-confirmation"].value="永久删除";
        if(switchPage)ctx.switchCatalog();else ctx.navigationId++;
        await button.onclick({currentTarget:button});
        assert.deepEqual(ctx.writes,[]);
    }
});
