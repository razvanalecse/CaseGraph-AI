const path=require('node:path');const root=path.resolve(__dirname,'..');const ts=require(path.join(root,'node_modules/typescript'));const fs=require('fs');const Module=require('module');const assert=require('node:assert/strict');
const p=path.join(root,'src/i18n/translate.ts');const code=ts.transpileModule(fs.readFileSync(p,'utf8'),{compilerOptions:{module:ts.ModuleKind.CommonJS,esModuleInterop:true,resolveJsonModule:true,target:ts.ScriptTarget.ES2023}}).outputText;const m=new Module(p,module);m.filename=p;m.paths=module.paths;m._compile(code,p);const{englishText:t,localiseProps,portfolioQuery}=m.exports;
for(const [a,b]of [['Dosare','Cases'],['Investighează dosarele noi (2)','Investigate new cases (2)'],['  Documente  ','  Documents  '],['3 cerințe obligatorii deschise','3 mandatory requirements open'],['Credite de refinanțat','Loans to refinance'],['420,000.00 lei','420,000.00 RON'],['Credit worksheet','Credit worksheet'],['CNP: 2900528284736','CNP: 2900528284736'],['RO37XTST1606900624094994','RO37XTST1606900624094994']])assert.equal(t(a),b,a);
const click=()=>{};const props=localiseProps('input',{value:'Titular',name:'salariu',placeholder:'Parolă',onClick:click});assert.equal(props.value,'Titular');assert.equal(props.name,'salariu');assert.equal(props.placeholder,'Password');assert.equal(props.onClick,click);
assert.equal(localiseProps('span',{'data-original':true,children:'Salariu net'}).children,'Salariu net');assert.equal(localiseProps('option',{children:'Titular'}).value,'Titular');assert.equal(localiseProps('option',{children:'Titular'}).children,'Applicant');assert.equal(localiseProps('code',{children:'Dosar'}).children,'Dosar');console.log('Localisation checks passed (labels, interpolation, whitespace, currency, IDs, original evidence, input values, option values, handlers and code).');

assert.equal(portfolioQuery('cases with edited documents'),'dosarele cu document editat');
assert.equal(portfolioQuery('how many cases have net salary below RON 5,000?'),'câte dosare au salariul net sub 5.000 lei?');
assert.match(portfolioQuery('cases with net salary above 7,000 RON'), /dosare cu salariul net peste 7.000 lei/);
console.log('English portfolio query adapters passed.');

assert.equal(t('Matricea de confuzie · B3 · CaseGraph (fără LLM)'), 'Confusion matrix · B3 · CaseGraph (without LLM)');

for (const [source, expected] of [
  ['Dosarul a fost deschis', 'Your case was opened'],
  ['Documentele au fost verificate automat', 'Your documents were checked automatically'],
  ['Avem nevoie de un document', 'We need a document'],
  ['Ți-am cerut extrasul de cont', 'We requested the bank statement'],
  ['Ai trimis extrasul de cont', 'You submitted the bank statement'],
  ['extrasul de cont (trimis ulterior)', 'the bank statement (submitted later)'],
]) assert.equal(t(source), expected, source);
console.log('Client portal timeline, requests and document labels passed.');

// Regressions found by reviewing all four roles, not just the main navigation.
for (const [source, expected] of [
 ['104 din 106 în sistem', '104 of 106 in the system'],
 ['47% din portofoliu', '47% of the portfolio'],
 ['34 peste SLA', '34 past SLA'],
 ['Clasificarea riscului', 'Risk classification'],
 ['Managementul riscului', 'Risk management'],
 ['Evaluarea impactului asupra drepturilor fundamentale', 'Fundamental rights impact assessment'],
 ['Ai preluat dosarul', 'You claimed the case'],
 ['Vă rugăm să transmiteți extrasul de cont complet pentru perioada 01–30 September 2026.', 'Please provide the complete bank statement for 01–30 September 2026.'],
 ['Adeverința de venit din dosar a depășit 45 zile. Vă rugăm să ne trimiteți o adeverință nouă, emisă în ultimele 30 zile.', 'The income certificate is over 45 days old. Please provide a new certificate issued within the last 30 days.'],
 ['adresa trebuie să înceapă cu http:// sau https://', 'the address must start with http:// or https://'],
]) assert.equal(t(source), expected, source);
const chartInput = [{ metric: 'Dovezi citate', task: 'Copierea datelor din PDF (nume, CNP, sume, date)', B3: 96 }];
const chartOutput = localiseProps(()=>null,{data:chartInput}).data;
assert.equal(chartOutput[0].metric,'Cited evidence');assert.equal(chartOutput[0].B3,96);
assert.equal(chartOutput[0].task,'Copying data from PDFs (name, personal ID number, amounts, dates)');
assert.equal(chartInput[0].metric,'Dovezi citate');
const series = localiseProps(()=>null,{dataKey:'B3 · verdict corect'});
assert.equal(series.dataKey,'B3 · verdict corect');assert.equal(series.name,'B3 · correct outcome');
assert.equal(m.exports.clientQuestion('How long does verification take?'),'Cât durează verificarea?');
assert.equal(m.exports.clientQuestion('How do I get a bank statement?'),'How do I get a extrasul de cont?');
console.log('All-role regressions passed (dashboard, compliance, requests, admin errors, chart axes/series and English client intents).');

// Walk every frontend page and shared TS module. Technical selectors and source
// evidence are not display copy. Check the final translated value, not the source.
const remaining=[];let checkedFiles=0;
const romanian=/[ăâîșțĂÂÎȘȚ]|\b(?:din|dosarul|alarme|peste|cerut|nevoie|pentru|trimis|sunt|fara|doar|lipsa|verificare|nume|salariu|documentul|nou|gata|jurnal|conturi|rapoarte|clasificarea|managementul|riscului|[a-z]+(?:ului|ilor|area|erea|irea))\b/;
function inspectDir(dir){for(const item of fs.readdirSync(dir,{withFileTypes:true})){
 const file=path.join(dir,item.name);if(item.isDirectory()){if(item.name!=='i18n')inspectDir(file);continue;}
 if(!/\.tsx?$/.test(file))continue;checkedFiles++;
 const sf=ts.createSourceFile(file,fs.readFileSync(file,'utf8'),ts.ScriptTarget.Latest,true,file.endsWith('.tsx')?ts.ScriptKind.TSX:ts.ScriptKind.TS);
 function inspect(n){if(ts.isJsxText(n)||ts.isStringLiteral(n)||ts.isNoSubstitutionTemplateLiteral(n)||ts.isTemplateHead(n)||ts.isTemplateMiddle(n)||ts.isTemplateTail(n)){
 const source=n.text?.trim();if(source && !source.includes('contenteditable=') && romanian.test(t(source)))remaining.push(`${path.relative(root,file)}:${sf.getLineAndCharacterOfPosition(n.getStart()).line+1}: ${t(source)}`);
 }ts.forEachChild(n,inspect);}inspect(sf);
}}
inspectDir(path.join(root,'src'));
assert.deepEqual(remaining,[],`Untranslated frontend copy:\n${remaining.join('\n')}`);
console.log(`English source audit passed across ${checkedFiles} frontend modules and pages.`);
assert.equal(t('Credit risk uses extracted data.'),'Credit risk uses extracted data.');
assert.equal(t('gata'),'complete');
assert.equal(t('494 apeluri.'),'494 calls.');
assert.equal(t('Jurnal intact: 887 înregistrări'),'Audit trail intact: 887 records');
assert.equal(t('Art. 6, Anexa III pct. 5(b)'),'Art. 6, Annex III point 5(b)');
console.log('Short labels, compliance evidence and unchanged English prose passed.');

assert.equal(t('Investigarea alarmelor false'),'Investigating false alerts');
const efficiencySource=fs.readFileSync(path.join(root,'../src/casegraph/routes/back_office.py'),'utf8');
const efficiencyCopy=[...efficiencySource.matchAll(/"(?:task|unit|how)"\s*:\s*"([^"]+)"/g)].map(match=>match[1]);
const efficiencyRemaining=efficiencyCopy.filter(source=>new RegExp(romanian.source,'i').test(t(source)));
assert.deepEqual(efficiencyRemaining,[],`Untranslated efficiency table copy: ${efficiencyRemaining.join('; ')}`);
console.log(`Efficiency task names, units and methods passed (${efficiencyCopy.length} server labels).`);
