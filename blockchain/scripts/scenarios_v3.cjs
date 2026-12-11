// ===================================================================
// scenarios_v3.cjs — Paper 2 (ديسمبر 2026): السيناريوهين 1 و3 على العقد v3 + فحوصات رفض على الشبكة الحقيقية
//
// Scenario 1 (تتبّع طبيعي بالأدوار الحقيقية): المصنّع ينشئ → الهيئة تعتمد → المصنّع يشحن ويرفع شهادة →
//   الموزّع يستلم → الهيئة تحجز → (محاولة تسليم وهي محجوزة تترفض) → الهيئة ترفع الحجز → الموزّع يسلّم
// Scenario 3 (انتهاء الصلاحية → الإتلاف → الدليل → السحب): الهيئة تعلن الانتهاء → المصنّع يتلف ويسجّل دليل الإتلاف →
//   الهيئة تسحب الدفعة → (محاولة اعتماد دفعة مسحوبة تترفض)
// فحوصات الرفض: كل عملية بتتجرّب من دور غلط (ومن محفظة غريبة مالهاش أي دور) بـ staticCall،
//   يعني بنسأل العقد "هتقبل ولا لأ؟" من غير ما نبعت معاملة — فمفيش رسوم. بنسجّل سبب الرفض اللي العقد رجّعه.
//
// التشغيل:  node scripts/scenarios_v3.cjs
// النتيجة: scenarios_v3_results.json (كل tx hash يتأكد على Etherscan، وكل فحص رفض بسببه)
// ===================================================================
require('dotenv').config();
const fs = require('fs');
const path = require('path');
const { ethers } = require('ethers');

const ROOT = path.join(__dirname, '..');
const OUT_FILE = path.join(ROOT, 'scenarios_v3_results.json');
const wallet = (raw, provider) => new ethers.Wallet(raw.trim().startsWith('0x') ? raw.trim() : '0x' + raw.trim(), provider);

async function main() {
  for (const n of ['SEPOLIA_RPC_URL', 'CONTRACT_ADDRESS_V3', 'MANUFACTURER_PRIVATE_KEY', 'DISTRIBUTOR_PRIVATE_KEY'])
    if (!(process.env[n] || '').trim()) throw new Error(`${n} is missing in .env`);
  const edaKey = process.env.EDA_PRIVATE_KEY || process.env.PRIVATE_KEY;
  if (!edaKey) throw new Error('EDA_PRIVATE_KEY (or PRIVATE_KEY) is missing in .env');

  const address = process.env.CONTRACT_ADDRESS_V3.trim();
  const dep = JSON.parse(fs.readFileSync(path.join(ROOT, 'deployment_v3.json'), 'utf-8'));
  if (dep.address.toLowerCase() !== address.toLowerCase()) throw new Error('CONTRACT_ADDRESS_V3 does not match deployment_v3.json');

  const provider = new ethers.JsonRpcProvider(process.env.SEPOLIA_RPC_URL, undefined, { cacheTimeout: -1 });
  const W = {
    EDA: wallet(edaKey, provider),
    Manufacturer: wallet(process.env.MANUFACTURER_PRIVATE_KEY, provider),
    Distributor: wallet(process.env.DISTRIBUTOR_PRIVATE_KEY, provider),
    Outsider: ethers.Wallet.createRandom().connect(provider)   // محفظة جديدة مالهاش أي دور (للفحوصات بس، مابتبعتش معاملات)
  };
  const { abi } = JSON.parse(fs.readFileSync(path.join(ROOT, 'artifacts', 'contracts', 'DrugTraceability.sol', 'DrugTraceability.json'), 'utf-8'));
  const C = Object.fromEntries(Object.entries(W).map(([r, w]) => [r, new ethers.Contract(address, abi, w)]));

  const steps = [];   // معاملات حقيقية
  const probes = [];  // فحوصات رفض (بدون معاملات)
  const save = () => fs.writeFileSync(OUT_FILE, JSON.stringify({
    contract: 'DrugTraceability v3', contractAddress: address, chainId: dep.chainId,
    generatedAt: new Date().toISOString(),
    wallets: { EDA: W.EDA.address, Manufacturer: W.Manufacturer.address, Distributor: W.Distributor.address, Outsider: W.Outsider.address },
    steps, probes,
    probeSummary: { total: probes.length, rejectedAsExpected: probes.filter(p => p.rejected).length }
  }, null, 2));

  async function step(scenario, label, role, fn) {
    const tx = await fn(C[role]);
    const r = await tx.wait();
    steps.push({ scenario, label, role, txHash: r.hash, blockNumber: r.blockNumber, gasUsed: r.gasUsed.toString() });
    console.log(`  ✓ ${label.padEnd(44)} ${role.padEnd(12)} tx ${r.hash}`);
    save();
  }
  // بنسأل العقد بـ staticCall: لو قبل يبقى ده فشل في الحوكمة (ونسجّله كده بأمانة)
  async function probe(scenario, label, role, fnName, args) {
    let rejected = false, reason = null;
    try { await C[role][fnName].staticCall(...args); }
    catch (e) { rejected = true; reason = e.reason || e.shortMessage || 'reverted'; }
    probes.push({ scenario, label, callerRole: role, function: fnName, args: args.map(String), rejected, reason });
    console.log(`  ${rejected ? '✗ rejected' : '!! ACCEPTED'}  ${label.padEnd(44)} ${role.padEnd(12)} ${reason || ''}`);
    save();
  }

  // ===== Scenario 1 =====
  console.log('\n===== Scenario 1: normal traceability with real roles =====');
  const b1 = Number(await C.EDA.nextBatchId());
  await probe('S1', 'Create batch without manufacturer role', 'Outsider', 'createBatch', ['Ibuprofen 400mg']);
  await probe('S1', 'Create batch as distributor', 'Distributor', 'createBatch', ['Ibuprofen 400mg']);
  await step('S1', `Create batch #${b1} (Ibuprofen 400mg)`, 'Manufacturer', c => c.createBatch('Ibuprofen 400mg'));
  await probe('S1', 'Ship before EDA approval', 'Manufacturer', 'advanceStage', [b1]);
  await probe('S1', 'Approve batch as manufacturer', 'Manufacturer', 'approveBatch', [b1]);
  await step('S1', 'Approve batch', 'EDA', c => c.approveBatch(b1));
  await probe('S1', 'Ship as distributor', 'Distributor', 'advanceStage', [b1]);
  await probe('S1', 'Ship as EDA', 'EDA', 'advanceStage', [b1]);
  await step('S1', 'Ship (Manufactured → Shipped)', 'Manufacturer', c => c.advanceStage(b1));
  await probe('S1', 'Attach certificate as distributor', 'Distributor', 'storeDocumentHash', [b1, 'bafkreiprobe']);
  const cert = process.env.S1_CERT_CID || '';
  if (cert) await step('S1', 'Attach quality certificate (IPFS CID)', 'Manufacturer', c => c.storeDocumentHash(b1, cert));
  else console.log('  (S1_CERT_CID not set in .env: certificate step skipped)');
  await probe('S1', 'Receive as manufacturer', 'Manufacturer', 'advanceStage', [b1]);
  await probe('S1', 'Receive as outsider', 'Outsider', 'advanceStage', [b1]);
  await step('S1', 'Receive (Shipped → Received)', 'Distributor', c => c.advanceStage(b1));
  await probe('S1', 'Quarantine as distributor', 'Distributor', 'quarantineBatch', [b1]);
  await step('S1', 'Quarantine batch', 'EDA', c => c.quarantineBatch(b1));
  await probe('S1', 'Deliver while quarantined', 'Distributor', 'advanceStage', [b1]);
  await step('S1', 'Release quarantine', 'EDA', c => c.releaseQuarantine(b1));
  await step('S1', 'Deliver (Received → Delivered)', 'Distributor', c => c.advanceStage(b1));
  await probe('S1', 'Advance beyond Delivered', 'Distributor', 'advanceStage', [b1]);

  // ===== Scenario 3 =====
  console.log('\n===== Scenario 3: expiry → disposal → evidence → recall =====');
  const b3 = Number(await C.EDA.nextBatchId());
  await step('S3', `Create batch #${b3} (Paracetamol 500mg)`, 'Manufacturer', c => c.createBatch('Paracetamol 500mg'));
  await step('S3', 'Approve batch', 'EDA', c => c.approveBatch(b3));
  await probe('S3', 'Declare expired as manufacturer', 'Manufacturer', 'markExpired', [b3]);
  await probe('S3', 'Dispose before expiry', 'Manufacturer', 'markDisposed', [b3]);
  await step('S3', 'Declare expired', 'EDA', c => c.markExpired(b3));
  await probe('S3', 'Ship an expired batch', 'Manufacturer', 'advanceStage', [b3]);
  await probe('S3', 'Record disposal as EDA', 'EDA', 'markDisposed', [b3]);
  await probe('S3', 'Record disposal as distributor', 'Distributor', 'markDisposed', [b3]);
  await probe('S3', 'Attach disposal evidence before disposal', 'Manufacturer', 'attachDisposalEvidence', [b3, 'bafkreiprobe']);
  await step('S3', 'Record disposal', 'Manufacturer', c => c.markDisposed(b3));
  const evid = process.env.S3_EVIDENCE_CID || '';
  if (evid) {
    await step('S3', 'Attach disposal evidence (IPFS CID)', 'Manufacturer', c => c.attachDisposalEvidence(b3, evid));
    await probe('S3', 'Overwrite disposal evidence', 'Manufacturer', 'attachDisposalEvidence', [b3, 'bafkreiprobe']);
  } else console.log('  (S3_EVIDENCE_CID not set in .env: evidence step skipped)');
  await probe('S3', 'Recall as manufacturer', 'Manufacturer', 'recallBatch', [b3]);
  await step('S3', 'Recall batch', 'EDA', c => c.recallBatch(b3));
  await probe('S3', 'Re-approve a recalled batch', 'EDA', 'approveBatch', [b3]);

  // قراءة الحالة النهائية من العقد (للتوثيق)
  const s1 = await C.EDA.getBatchStatus(b1), s3 = await C.EDA.getBatchStatus(b3);
  const finalState = (s) => ({ stage: Number(s.stage), waste: Number(s.waste), approved: s.approved, recalled: s.isRecalled, quarantined: s.isQuarantined, custodian: s.currentCustodian });
  const out = JSON.parse(fs.readFileSync(OUT_FILE, 'utf-8'));
  out.batches = { S1: { batchId: b1, final: finalState(s1), stageActors: await C.EDA.getStageActors(b1) },
                  S3: { batchId: b3, final: finalState(s3), disposalEvidence: await C.EDA.disposalEvidence(b3) } };
  fs.writeFileSync(OUT_FILE, JSON.stringify(out, null, 2));

  console.log(`\nProbes rejected as expected: ${out.probeSummary.rejectedAsExpected}/${out.probeSummary.total}`);
  console.log(`Dashboard: http://localhost:3000/index_en.html?batchId=${b1}  (Scenario 1)   ?batchId=${b3}  (Scenario 3)`);
  console.log(`Saved ${path.basename(OUT_FILE)}`);
}

main().catch(e => { console.error(e.shortMessage || e.message); process.exitCode = 1; });
