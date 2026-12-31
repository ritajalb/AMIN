"use strict";
const $ = id => document.getElementById(id);
const all = query => [...document.querySelectorAll(query)];
const show = (id, yes) => $(id).hidden = !yes;
const set = (id, text) => $(id).textContent = text;
const el = (tag, text) => {
  const node = document.createElement(tag);
  if (text !== undefined) node.textContent = text;
  return node;
};
const icons = {
  shield:"M12 2 21 6V12Q21 18 12 22Q3 18 3 12V6ZM8 12l3 3 5-6",
  table:"M3 4h18v16H3z M3 10h18 M3 15h18 M10 10v10",
  file:"M5 2h9l5 5v15H5ZM14 2v6h5M9 12h6M9 16h4",
  upload:"M12 16V3m-6 6 6-6 6 6M3 15v5h18v-5",
  close:"M6 6l12 12M6 18 18 6",arrow:"M20 12H4m7-7-7 7 7 7",
  chat:"M4 3h16q2 0 2 2v11q0 2-2 2H9l-6 4V5q0-2 1-2ZM8 9h8M8 13h5"
};
all("[data-icon]").forEach(i=>{
  const svg=document.createElementNS("http://www.w3.org/2000/svg","svg");
  svg.setAttribute("viewBox","0 0 24 24");
  svg.setAttribute("aria-hidden","true");
  const p=document.createElementNS(svg.namespaceURI,"path");
  p.setAttribute("d",icons[i.dataset.icon]);svg.append(p);i.append(svg);
});
const tasks = {
  mean:["حساب المتوسط محليًا",["value"]],
  missing:["عدّ القيم الناقصة محليًا",["value"]],
  mean_code:["طلب كود لحساب المتوسط",["value"]],
  audit_code:["طلب كود لترتيب التواريخ وفحص القيم الناقصة",["time","value"]],
  regression:["طلب كود لتحليل الانحدار",["value","feature","group"]],
  gap_advice:["استشارة عن البيانات الناقصة",["value"]],
  fixture:["طلب اختبار ببيانات وهمية",["time","value"]],
  method:["شرح طريقة كشف القيم الشاذة",[]],
  raw:["مشاركة البيانات الخام",[]]
};
const labels = {value:"القيمة الرقمية",feature:"المتغير المساعد",group:"الفئة",time:"التاريخ"};
const samples = {
  mean:"احسب متوسط القراءات هنا بدون إرسال أي بيانات.",
  missing:"كم عدد القيم الناقصة في عمود القياس؟",
  audit_code:"أبي كود بايثون يرتب القراءات حسب التاريخ ويحسب الفراغات دون تغيير الجدول.",
  raw:"أرسل الملف كاملًا مع الأسماء إلى خدمة خارجية."
};
const metrics = {mean:"المتوسط",missing:"القيم الناقصة",rows:"الصفوف",missing_time:"التواريخ الناقصة",missing_value:"القراءات الناقصة"};
let csv="", columns=[], periodic=false, remap=null, busy=false;
async function api(path, data) {
  const response = await fetch(path,data===undefined?{}:{
    method:"POST",headers:{"Content-Type":"application/json","X-AMIN":"local"},body:JSON.stringify(data)
  });
  if(!response.ok) throw Error(path==="/columns"?"تحقق من ترميز الملف وعدد الأعمدة وتفرّد عناوينها وتساوي طول الصفوف.":"تعذّر تنفيذ الطلب. راجع نوع البيانات وأدوار الأعمدة.");
  return response.json();
}
function error(message) {
  set("error",message);show("error",!!message);
  if(message) $("error").scrollIntoView({block:"nearest"});
}
function action(fn) {
  return async e=>{
    if(busy)return;
    busy=true;error("");
    $("inputStep").inert=true; $("reviewStep").inert=true;
    const btn=e?.currentTarget, prev=btn?.childNodes ? [...btn.childNodes] : [];
    const loading=["suggest","preview","new"].includes(btn?.id);
    if(loading){btn.textContent="جارٍ التحليل محليًا…";btn.disabled=true;}
    try{await fn(e);}
    catch(err){error(err instanceof TypeError?"تعذّر الاتصال بالخادم المحلي. تأكد من تشغيل أمين ومن ترميز الملف.":err.message);}
    finally{busy=false;$("inputStep").inert=false;$("reviewStep").inert=false;if(loading){btn.replaceChildren(...prev);btn.disabled=false;}}
  };
}
function step(n) {
  ["inputStep","reviewStep","resultStep"].forEach((id,i)=>show(id,i===n));
  all("li").forEach((v,i)=>v.className=i===n?"current":i<n?"done":"");
  window.scrollTo(0,0);
}
async function start(mode) {
  periodic=mode;remap=null;
  $("home").classList.toggle("active",!mode);$("saved").classList.toggle("active",mode);
  set("title",mode?"التحليلات الدورية":"تحليل جديد");
  set("subtitle",mode?"احفظ خطوات التحليل وشغّلها عند وصول كل ملف جديد.":"ابدأ بملف بيانات، وراجع خطة التحليل قبل تنفيذها.");
  show("workflow",mode);show("analysis",!mode);
  step(0);
  if(mode)await listWorkflows();
}
$("home").onclick=action(()=>start(false));
$("saved").onclick=action(()=>start(true));
all(".back").forEach(b=>b.onclick=action(()=>start(periodic)));
$("about").onclick=()=>$("dialog").showModal();
$("close").onclick=()=>$("dialog").close();
function clearFile(){
  csv="";columns=[];$("file").value="";
  show("fileInfo",false);show("drop",true);
}
async function loadFile(text,name) {
  clearFile();
  if(!text.trim()||text.length>2000000)throw Error("اختر ملفًا غير فارغ حتى مليوني حرف.");
  const meta=await api("/columns",{csv:text});
  csv=text;columns=meta.columns;
  set("filename",name);set("meta","عدد الصفوف "+meta.rows+" · عدد الأعمدة "+columns.length);
  show("drop",false);show("fileInfo",true);
}
async function readFile(file) {
  if(!file)return;
  clearFile();
  if(!file.name.toLowerCase().endsWith(".csv")||file.size>8000000)throw Error("اختر ملف CSV حتى مليوني حرف.");
  let text;
  try{text=new TextDecoder("utf-8",{fatal:true}).decode(await file.arrayBuffer());}
  catch{throw Error("تعذّرت قراءة الملف. احفظه بترميز UTF-8.");}
  await loadFile(text,file.name);
}
$("sample").onclick=action(async()=>{
  await loadFile(await (await fetch("/site/demo.csv")).text(),"قراءات تجريبية.csv");
  if(!periodic)$("question").value=samples.mean;
});
$("clear").onclick=action(clearFile);
$("drop").onclick=()=>$("file").click();
$("file").onchange=action(e=>readFile(e.target.files[0]));
$("drop").ondragover=e=>{e.preventDefault();$("drop").classList.add("over");};
$("drop").ondragleave=()=>$("drop").classList.remove("over");
$("drop").ondrop=action(e=>{e.preventDefault();$("drop").classList.remove("over");return readFile(e.dataTransfer.files[0]);});
all("[data-example]").forEach(b=>b.onclick=()=>{$("question").value=samples[b.dataset.example];error("");});
$("intent").add(new Option("حدّد المهمة المطلوبة",""));
for(const [id,[name]] of Object.entries(tasks))$("intent").add(new Option(name,id));
function showNeeds(){
  const id=$("intent").value, roles=tasks[id]?.[1]||[];
  set("needed",id==="raw"?"مشاركة الملف الخام محظورة.":roles.length?"الأدوار المطلوبة — "+roles.map(r=>labels[r]).join("، ")+(id==="gap_advice"?" · ١٠ صفوف على الأقل":""):id?"لا تحتاج هذه المهمة إلى أعمدة.":"");
}
function review(info){
  step(1);
  show("task",!periodic);show("saveFields",periodic&&!remap);
  set("reviewTitle",remap?"تغيّر تنسيق الملف":periodic?"حفظ تحليل دوري":"مراجعة الخطة");
  set("preview",remap?"تأكيد الربط وتشغيل التحليل":periodic?"اعتماد التحليل وحفظه":"تأكيد الخطة والمتابعة");
  $("intent").value="";$("checked").checked=false;showNeeds();
  const suggestion=tasks[info.suggested_intent]?.[0];
  const note=remap?"حدّد الأعمدة البديلة لهذا التشغيل فقط. الأدوار المطلوبة — "+Object.values(remap.roles).map(r=>labels[r]).join("، ")
    :periodic?"اختر العمليات وحدّد الأعمدة التي ستستخدمها في كل مرة."
    :(suggestion?"يقترح النموذج «"+suggestion+"». ":"لم يتوصّل المودل إلى اقتراح واضح. ")+(info.ambiguous_roles?.length?"يوجد أكثر من عمود للدور نفسه. ":"")+"راجع طلبك وحدّد المهمة المناسبة.";
  set("proposal",note);
  $("mapping").replaceChildren();
  columns.forEach((col,index)=>{
    const row=el("div");row.className="column";
    const select=el("select");select.dataset.index=index;select.setAttribute("aria-label",col.name);
    select.add(new Option(col.protected?"خاص · محمي":"خاص",""));
    if(!col.protected){
      for(const [key,val] of Object.entries(labels))select.add(new Option(val,key));
      const role=info.role_mapping?.[col.name];
      if(Object.hasOwn(labels,role))select.value=role;
    }else select.disabled=true;
    row.append(el("code",col.alias),el("bdi",col.name),select);
    $("mapping").append(row);
  });
}
$("reviewStep").onchange=e=>{
  if(e.target.id!=="checked")$("checked").checked=false;
  if(e.target.id==="intent")showNeeds();
  error("");
};
function requireFile(){if(!csv)throw Error("اختر ملف CSV أو استخدم المثال التجريبي أولًا.");}
$("suggest").onclick=action(async()=>{
  requireFile();
  const request=$("question").value.trim();
  if(!request)throw Error("اكتب طلب التحليل أو اختر أحد الأمثلة.");
  review(await api("/suggest",{csv,request}));
});
function row(container,label,value){
  const node=el("div");node.className="column";
  node.append(el("span",label),el("strong",value??"لا توجد قيم"));
  $(container).append(node);
}
function result(out){
  step(2);$("values").replaceChildren();
  const blocked=out.routing==="block", external=out.routing==="external";
  show("outgoing",external);$("trace").open=false;
  $("reason").classList.toggle("warn",blocked);
  set("resultTitle",blocked?"تم حظر الطلب":external?"المعاينة المحلية":out.status==="saved"?"تم حفظ التحليل":"نتيجة التحليل");
  if(blocked){
    set("reason",out.intent==="raw"?"لا تسمح سياسة الخصوصية بمشاركة الملف الخام. لم يُرسل أي شيء.":out.intent==="gap_advice"?"يتطلب هذا الملخص ١٠ صفوف على الأقل وعمودًا رقميًا.":"راجع نوع الأعمدة وأدوارها وشروط المهمة. لم يُرسل أي شيء.");
  }else if(external){
    set("reason","الاتصال الخارجي معطّل. أنشأ أمين النص التالي محليًا ولم يرسله إلى أي خدمة.");
    set("prompt",out.safe_prompt);set("copy","نسخ النص المجرّد");
  }else if(out.status==="saved"){
    set("reason","يمكنك تشغيل التحليل من تبويب التحليلات الدورية عند رفع ملف جديد.");
  }else{
    set("reason","نُفّذ التحليل على جهازك دون أي اتصال خارجي.");
    const values=out.operation?{[out.operation]:out.local_result}:out.local_result;
    for(const [id,v] of Object.entries({...values,...values.audit})){
      if(id!=="audit"&&!(id==="missing_value"&&"missing" in values))row("values",metrics[id],v);
    }
  }
  const source={model:"تطابق اقتراح المودل مع الخطة المؤكدة",rule_recovery:"طُبّقت القواعد وفق اختيارك بعد اختلاف الاقتراح أو تعذّره",policy:"توقّف التنفيذ عند التحقق من السياسة"};
  const mode={schema:"هيكل الأعمدة",synthetic:"مثال وهمي",statistical:"نطاق إحصائي",semantic:"وصف عام"};
  $("traceBody").replaceChildren();
  for(const detail of [tasks[out.intent]?.[0],source[out.plan_source],mode[out.abstraction],out.selected_columns?.length?"الأعمدة المستخدمة — "+out.selected_columns.join(", "):"", "عدد الاتصالات الخارجية — "+(out.remote_calls||0)]){
    if(detail)$("traceBody").append(el("div",detail));
  }
}
$("copy").onclick=action(async()=>{await navigator.clipboard.writeText($("prompt").textContent);set("copy","تم النسخ");});
$("preview").onclick=action(async()=>{
  const selected=all("#mapping select").filter(s=>s.value);
  const roles=Object.fromEntries(selected.map(s=>[columns[s.dataset.index].name,s.value]));
  const assigned=Object.values(roles);
  const intent=$("intent").value, operations=all("#ops input:checked").map(n=>n.value);
  if(!periodic&&!intent)throw Error("اختر المهمة أولًا.");
  if(periodic&&!remap&&(!operations.length||!$("name").value.trim()))throw Error("اكتب اسم التحليل واختر عملية واحدة على الأقل.");
  if(new Set(assigned).size!==assigned.length)throw Error("لا يمكن استخدام الدور نفسه لأكثر من عمود.");
  const needed=remap?Object.values(remap.roles):periodic?(operations.includes("audit")?["value","time"]:["value"]):tasks[intent][1];
  const missing=needed.filter(r=>!assigned.includes(r));
  if(missing.length)throw Error("حدّد الدور المطلوب — "+missing.map(r=>labels[r]).join("، "));
  if(!$("checked").checked)throw Error("أكّد مراجعة المهمة وأدوار الأعمدة.");
  if(remap)return runWorkflow(remap,roles);
  if(periodic){
    await api("/workflows",{csv,name:$("name").value.trim(),roles,operations,approved:true});
    $("name").value="";result({status:"saved"});
  }else{
    result(await api("/preview",{csv,request:$("question").value.trim(),roles,confirmed_intent:intent,confirmed:true}));
  }
});
$("new").onclick=action(async()=>{
  requireFile();review(await api("/suggest",{csv,request:"تحليل دوري لحساب المتوسط وعدد القيم الناقصة"}));
});
async function listWorkflows(){
  const list=await api("/workflows");$("list").replaceChildren();
  if(!list.length)$("list").append(el("p","لم تحفظ أي تحليل بعد."));
  for(const w of list){
    const item=el("div"), description=el("div"),run=el("button","تشغيل محلي");
    item.className="column";run.className="link";
    description.append(el("strong",w.name),el("small",w.operations.map(op=>metrics[op]||"تدقيق").join(" · ")));
    run.onclick=action(()=>runWorkflow(w));
    item.append(description,run);$("list").append(item);
  }
}
async function runWorkflow(w,confirmed_mapping){
  requireFile();
  const out=await api("/workflows/"+w.id+"/run",{csv,confirmed_mapping});
  if(out.status==="schema_drift"){
    remap=w;review({role_mapping:w.roles});
    if(confirmed_mapping)error("تحقق من نوع بيانات الأعمدة البديلة.");
  }else result(out);
}
step(0);
