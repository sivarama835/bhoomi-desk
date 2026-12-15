const { chromium } = require('playwright');
const fs = require('fs');
const path = require('path');
const os = require('os');
const APP = path.join(__dirname, '..', 'index.html');
const FIX = path.join(__dirname, 'fixtures');
const OUT = process.env.OUT_DIR || os.tmpdir();
(async () => {
  const xlsx = fs.readFileSync(path.join(FIX, 'xlsx-stub.js'), 'utf8');
  const html = fs.readFileSync(APP, 'utf8').replace(/<script src="https:[^"]+xlsx[^"]+"><\/script>/, '<script>' + xlsx + '</script>');
  const now = new Date().toISOString();
  const data = {
    settings: [{ id: 'main', recordingTriggerId: 'trig_test' }],
    leads: [{ id: 'l9', name: 'Ravi Kumar', phone: '9848012345', stage: 'Contacted', createdAt: now, activities: [] }],
    sellers: [], properties: [],
    recordings: [{ id: 'r0', status: 'done', assetId: 'a'.repeat(32), fileName: 'old call.m4a', uploadedAt: now, summary: 'Wants a Chirala plot.', transcript: 'Namaskaram...', result: { kind: 'buyer', leadId: 'l9' } }]
  };
  const audio = path.join(OUT, 'call 1.m4a'); fs.writeFileSync(audio, Buffer.alloc(2048, 7));
  const photo = path.join(OUT, 'board.png'); fs.writeFileSync(photo, Buffer.from('iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNk+M9QDwADhgGAWjR9awAAAABJRU5ErkJggg==', 'base64'));
  const mock = `<script>window.__saved=[];window.__fired=[];window.__uploads=[];const D=${JSON.stringify(data)};
  const samp=async()=>({text:"x"});
  samp.limits=async()=>({maxPromptBytes:262144,images:{maxCount:5,maxInputBytes:5e6,mediaTypes:["image/jpeg","image/png"]}});
  samp.json=async(input,o)=>({kind:"seller",summary:"Plot for sale board at Vodarevu.",person:{name:"Narayana",phone:"9000011111",town:"Chirala"},property:{kind:"Plot",location:"Vodarevu",district:"Bapatla",area:200,areaUnit:"sq.yd",length:30,breadth:60,facing:"East",priceLakhs:24,approval:"DTCP",approvalNo:"LP 12/2025"},notes:"Beach road"});
  window.claude={use:async n=>{ if(n==='db'){return {collection:c=>({onSnapshot(cb){setTimeout(()=>cb({docs:(D[c]||[]).map(d=>({id:d.id,data:()=>d})),metadata:{fromCache:false}}),10);return()=>{}},doc:id=>({set:async(b)=>{window.__saved.push([c,id,b])},delete:async()=>{}})})}}
   if(n==='assets') return {upload:async(b,o)=>{ window.__uploads.push([o&&o.type, b.size, b.type]); return {id:'f'.repeat(32)}; },delete:async()=>({deleted:true})};
   if(n==='mcp') return {callTool:async(s,t,i)=>{ window.__fired.push([s,t,i.trigger_id]); return {payload:{}}; }};
   if(n==='sample') return samp; return null;}};</script>`;
  const b = await chromium.launch(); const pg = await b.newPage({ viewport: { width: 1280, height: 900 } });
  const errs = []; pg.on('pageerror', e => errs.push(e.message));
  await pg.setContent('<!doctype html><html><head><meta charset=utf8></head><body>' + mock + html + '</body></html>');
  await pg.waitForTimeout(400);
  // audio upload
  await pg.click('#uploadBtn');
  await pg.setInputFiles('#upAudio', audio); await pg.waitForTimeout(100);
  console.log('info:', await pg.textContent('#upInfo'));
  await pg.selectOption('#upRole', 'buyer'); await pg.fill('#upPhone', '98480 12345');
  await pg.click('#upGo'); await pg.waitForTimeout(400);
  const st = await pg.evaluate(() => ({ uploads: window.__uploads, fired: window.__fired, rec: window.__saved.filter(x => x[0] === 'recordings').map(x => ({ status: x[2].status, file: x[2].fileName, role: x[2].roleHint, phone: x[2].phoneHint })) }));
  console.log('audio:', JSON.stringify(st));
  if (!st.rec.length || st.rec[0].status !== 'pending' || st.uploads[0][0] !== 'application/json' || !st.fired.length) errs.push('audio upload flow broken');
  console.log('hash:', await pg.evaluate(() => location.hash));
  await pg.waitForTimeout(150);
  console.log('uploads tab:', (await pg.textContent('#app')).replace(/\s+/g, ' ').slice(0, 260));
  // photo upload -> seller + property form
  await pg.click('#uploadBtn');
  await pg.setInputFiles('#upPhotos', photo); await pg.click('#upGo'); await pg.waitForTimeout(500);
  console.log('choice:', (await pg.textContent('#dlg')).replace(/\s+/g, ' ').slice(0, 200));
  await pg.click('[data-pc="seller"]'); await pg.waitForTimeout(300);
  const form = await pg.evaluate(() => ({ seller: document.querySelector('#fs_name')?.value, phone: document.querySelector('#fs_phone')?.value, village: document.querySelector('#fs_village')?.value, loc: document.querySelector('#f_location')?.value, area: document.querySelector('#f_area')?.value, price: document.querySelector('#f_price')?.value, facing: document.querySelector('#f_facing')?.value, approvalNo: document.querySelector('#f_approvalNo')?.value, media: document.querySelectorAll('#mediaGrid .thumb').length }));
  console.log('form:', JSON.stringify(form));
  if (form.seller !== 'Narayana' || form.loc !== 'Vodarevu' || form.price !== '24' || form.media !== 1) errs.push('photo to seller form broken');
  await pg.click('#formSave'); await pg.waitForTimeout(300);
  const sp = await pg.evaluate(() => window.__saved.filter(x => x[0] === 'sellers' || x[0] === 'properties').map(x => x[0] + ':' + (x[2].name || x[2].location) + ':' + (x[2].media ? x[2].media.length : '')));
  console.log('saved seller/property:', JSON.stringify(sp));
  await pg.screenshot({ path: path.join(OUT, 'uploads.png') });
  console.log('errors:', errs);
  if (errs.length) process.exitCode = 1;
  await b.close();
})();
