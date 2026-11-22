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
  const data = { leads: [{ id: 'l1', name: 'Old Customer', phone: '9848012345', interest: 'Plot', stage: 'New', createdAt: now, activities: [] }], properties: [], sellers: [] };
  const transcripts = { tool: 'bhoomi-desk-transcribe', version: 1, calls: [
    { id: 'c1', file: '+919848012345_20261119093000.mp3', date: '2026-11-19T09:30', phone: '9848012345', contact: '', durationSec: 180, language: 'te', text: 'Namaskaram, Chirala lo 200 gajalu plot kavali, budget 30 lakhs.' },
    { id: 'c2', file: 'Ravi Kumar_20261120_103000.m4a', date: '2026-11-20T10:30', phone: '', contact: 'Ravi Kumar', durationSec: 240, language: 'te', text: 'Amaravati daggara venture plots gurinchi adigaru, 9876543210 ki call cheyandi.' }
  ] };
  const tfile = path.join(OUT, 'bhoomi-transcripts.json'); fs.writeFileSync(tfile, JSON.stringify(transcripts));
  const mock = `<script>window.__saved=[];const D=${JSON.stringify(data)};
  const samp=async()=>({text:"x"});
  samp.json=async(input)=>{ if(/Chirala lo/.test(input)) return {isPropertyEnquiry:true,role:"Buyer",name:"",phone:"",town:"Bapatla",budgetLakhs:30,preferredSites:["Chirala"],interest:"Plot",sizeWanted:"200 sq.yd",facingPref:"East",timeline:"Within 1 month",loan:false,summary:"Wants a 200 sq.yd plot in Chirala for about 30 lakhs.",keyPoints:["East facing","Visit this Sunday"],nextStep:"Share Chirala plots",followUpDate:"2026-11-23"};
    return {isPropertyEnquiry:true,role:"Buyer",name:"Ravi Kumar",phone:"9876543210",town:"Guntur",budgetLakhs:null,preferredSites:["Amaravati"],interest:"Venture",sizeWanted:"",facingPref:"Any",timeline:"",loan:true,summary:"Asked about venture plots near Amaravati.",keyPoints:["Needs loan"],nextStep:"",followUpDate:""}; };
  window.claude={use:async n=>{ if(n==='db'){return {collection:c=>({onSnapshot(cb){setTimeout(()=>cb({docs:(D[c]||[]).map(d=>({id:d.id,data:()=>d})),metadata:{fromCache:false}}),10);return()=>{}},doc:id=>({set:async(b)=>{window.__saved.push([c,id,b])},delete:async()=>{}})})}}
   if(n==='sample') return samp; return null;}};</script>`;
  const b = await chromium.launch(); const pg = await b.newPage({ viewport: { width: 1280, height: 900 } });
  const errs = []; pg.on('pageerror', e => errs.push(e.message));
  await pg.setContent('<!doctype html><html><head><meta charset=utf8></head><body>' + mock + html + '</body></html>');
  await pg.waitForTimeout(400);
  await pg.evaluate(() => location.hash = '#leads'); await pg.waitForTimeout(150);
  await pg.click('[data-act="importCalls"]');
  await pg.setInputFiles('#callFile', tfile); await pg.waitForTimeout(200);
  console.log('file info:', await pg.textContent('#callFileInfo'));
  await pg.click('#callGo'); await pg.waitForTimeout(400);
  console.log('review:', (await pg.textContent('#callRev')).replace(/\s+/g, ' ').slice(0, 400));
  await pg.click('#crGo'); await pg.waitForTimeout(300);
  const saved = await pg.evaluate(() => window.__saved.map(([c, id, b]) => ({ c, id, name: b.name, phone: b.phone, town: b.location, sites: b.preferredSites, budget: b.budget, calls: (b.calls || []).length, stage: b.stage, next: b.nextFollowUp })));
  console.log('saved:', JSON.stringify(saved));
  if (!saved.find(s => s.id === 'l1' && s.calls === 1 && s.sites === 'Chirala')) errs.push('existing lead not updated');
  if (!saved.find(s => s.phone === '9876543210' && s.name === 'Ravi Kumar')) errs.push('new lead not created');
  await pg.click('tr[data-lead], .card[data-lead="l1"]').catch(() => {});
  await pg.evaluate(() => { location.hash = '#leads'; });
  await pg.screenshot({ path: path.join(OUT, 'calls.png') });
  console.log('errors:', errs);
  if (errs.length) process.exitCode = 1;
  await b.close();
})();
