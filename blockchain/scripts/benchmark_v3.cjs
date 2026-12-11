// ===================================================================
// benchmark_v3.cjs — Paper 2 (ديسمبر 2026)
// الجزء A: نفس منهجية benchmark_v2.js بالظبط (20 دفعة × 5 عمليات = 100 معاملة، ونفس الإحصائيات)
//   createBatch, approveBatch, advanceStage (شحن), markExpired, markDisposed
//   الفرق الوحيد: كل عملية بتتعمل بمحفظة الدور الصح (المصنّع/الهيئة)، لأن العقد v3 بيفرض كده.
//   فالمقارنة مع v2 عادلة: نفس العمليات، نفس العدد، نفس الشبكة — والفرق في الـ gas هو تمن الحوكمة.
// الجزء B (جديد): العمليات اللي ماكانتش موجودة في v2، على GOV_BATCHES دفعات (افتراضي 5):
//   ship → storeDocumentHash → receive → quarantine → releaseQuarantine → deliver →
//   markExpired → markDisposed → attachDisposalEvidence → recallBatch
// بيسجّل لكل معاملة: tx hash + الـ block + gas + سعر الـ gas + الرسوم + وقت التأكيد.
// بيحفظ بعد كل دفعة في benchmark_results_v3.json (ملف v2 مايتلمسش).
// التشغيل:  node scripts/benchmark_v3.cjs
// بيقرأ من .env: SEPOLIA_RPC_URL, CONTRACT_ADDRESS_V3, EDA_PRIVATE_KEY|PRIVATE_KEY,
//               MANUFACTURER_PRIVATE_KEY, DISTRIBUTOR_PRIVATE_KEY   (اختياري: GOV_BATCHES)
// ===================================================================
require('dotenv').config();
const fs = require('fs');
const path = require('path');
const { ethers } = require('ethers');

const ROOT = path.join(__dirname, '..');
const OUT_FILE = path.join(ROOT, 'benchmark_results_v3.json');
const N_BATCHES = 20;
const GOV_BATCHES = Math.max(0, parseInt(process.env.GOV_BATCHES || '5', 10));
const OPS_A = ['createBatch', 'approveBatch', 'advanceStage', 'markExpired', 'markDisposed'];
const OPS_B = ['ship', 'storeDocumentHash', 'receive', 'quarantineBatch', 'releaseQuarantine', 'deliver',
               'markExpired', 'markDisposed', 'attachDisposalEvidence', 'recallBatch'];

function mean(arr) { return arr.reduce((s, v) => s + v, 0) / arr.length; }
function median(arr) {
  const s = [...arr].sort((a, b) => a - b); const m = Math.floor(s.length / 2);
  return s.length % 2 === 0 ? (s[m - 1] + s[m]) / 2 : s[m];
}
function stdDev(arr) { // Sample SD (n-1)، نفس v1 وv2
  if (arr.length < 2) return 0;
  const m = mean(arr); return Math.sqrt(arr.reduce((s, v) => s + (v - m) ** 2, 0) / (arr.length - 1));
}
function percentile95(arr) {
  const s = [...arr].sort((a, b) => a - b);
  return s[Math.max(0, Math.min(Math.ceil(0.95 * s.length) - 1, s.length - 1))];
}
function stats(values) {
  return { mean: Math.round(mean(values)), median: Math.round(median(values)), stdDev: Math.round(stdDev(values)),
           p95: Math.round(percentile95(values)), min: Math.min(...values), max: Math.max(...values) };
}
function summarize(rows, op) {
  const ops = rows.filter(r => r.operation === op);
  if (ops.length === 0) return { operation: op, count: 0 };
  return {
    operation: op, count: ops.length, roles: [...new Set(ops.map(r => r.role))],
    gasUsed: stats(ops.map(r => Number(r.gasUsed))),
    confirmationTimeMs: stats(ops.map(r => r.confirmationTimeMs)),
    feeEth: { mean: mean(ops.map(r => r.feeEth)), total: ops.reduce((s, r) => s + r.feeEth, 0) }
  };
}

// CID تجريبي: "bafkrei" + 52 حرف base32 (من keccak256) = 59 حرف، نفس شكل وطول CIDv1 الحقيقي
function fakeCid(seed) {
  const bytes = ethers.getBytes(ethers.id(seed)); const alphabet = 'abcdefghijklmnopqrstuvwxyz234567';
  let bits = 0, value = 0, out = '';
  for (const b of bytes) { value = (value << 8) | b; bits += 8; while (bits >= 5) { out += alphabet[(value >>> (bits - 5)) & 31]; bits -= 5; } }
  return ('bafkrei' + out).slice(0, 59);
}
const wallet = (raw, provider) => new ethers.Wallet(raw.trim().startsWith('0x') ? raw.trim() : '0x' + raw.trim(), provider);

async function main() {
  for (const n of ['SEPOLIA_RPC_URL', 'CONTRACT_ADDRESS_V3', 'MANUFACTURER_PRIVATE_KEY', 'DISTRIBUTOR_PRIVATE_KEY'])
    if (!(process.env[n] || '').trim()) throw new Error(`${n} is missing in .env`);
  const edaKey = process.env.EDA_PRIVATE_KEY || process.env.PRIVATE_KEY;
  if (!edaKey) throw new Error('EDA_PRIVATE_KEY (or PRIVATE_KEY) is missing in .env');

  // ===== فحوصات أمان قبل ما نصرف أي ETH =====
  // 1) العنوان لازم يطابق deployment_v3.json (عشان مانكررش لخبطة العناوين بتاعة v1)
  const address = process.env.CONTRACT_ADDRESS_V3.trim();
  const depFile = path.join(ROOT, 'deployment_v3.json');
  if (!fs.existsSync(depFile)) throw new Error('deployment_v3.json not found. Run deploy_v3.cjs first.');
  const dep = JSON.parse(fs.readFileSync(depFile, 'utf-8'));
  if (dep.address.toLowerCase() !== address.toLowerCase())
    throw new Error(`CONTRACT_ADDRESS_V3 (${address}) لا يطابق العنوان في deployment_v3.json (${dep.address})`);

  const provider = new ethers.JsonRpcProvider(process.env.SEPOLIA_RPC_URL, undefined, { cacheTimeout: -1 });
  const net = await provider.getNetwork();
  if (Number(net.chainId) !== dep.chainId) throw new Error(`Network chainId ${net.chainId} differs from deployment (${dep.chainId})`);
  const W = { EDA: wallet(edaKey, provider), Manufacturer: wallet(process.env.MANUFACTURER_PRIVATE_KEY, provider), Distributor: wallet(process.env.DISTRIBUTOR_PRIVATE_KEY, provider) };
  const { abi } = JSON.parse(fs.readFileSync(path.join(ROOT, 'artifacts', 'contracts', 'DrugTraceability.sol', 'DrugTraceability.json'), 'utf-8'));
  const C = Object.fromEntries(Object.entries(W).map(([r, w]) => [r, new ethers.Contract(address, abi, w)]));

  // 2) الأدوار متظبطة على العقد
  if ((await C.EDA.eda()).toLowerCase() !== W.EDA.address.toLowerCase()) throw new Error('EDA key is not the EDA of this contract');
  if (!(await C.EDA.approvedManufacturers(W.Manufacturer.address))) throw new Error('Manufacturer wallet is not approved. Run setup_roles_v3.cjs');
  if (!(await C.EDA.approvedDistributors(W.Distributor.address))) throw new Error('Distributor wallet is not approved. Run setup_roles_v3.cjs');

  // 3) الرصيد كفاية؟ التقدير بأرقام الـ gas على Sepolia بعد Glamsterdam (حوالي 3.35× المحلي في v2)
  //    × سعر الـ gas الحالي × 2 هامش أمان. لو الرصيد أقل، السكربت يقف قبل ما يصرف أي حاجة.
  const fee = await provider.getFeeData();
  const price = (fee.gasPrice ?? fee.maxFeePerGas ?? 0n);
  const needGas = {
    Manufacturer: 1150000n * BigInt(N_BATCHES) + 2300000n * BigInt(GOV_BATCHES),
    EDA: 280000n * BigInt(N_BATCHES) + 600000n * BigInt(GOV_BATCHES),
    Distributor: 800000n * BigInt(GOV_BATCHES)
  };
  const balanceBefore = {};
  for (const r of Object.keys(W)) {
    balanceBefore[r] = await provider.getBalance(W[r].address);
    const need = needGas[r] * price * 2n;
    console.log(`${r.padEnd(12)} ${W[r].address}  balance ${ethers.formatEther(balanceBefore[r])} ETH  (estimated need ≈ ${ethers.formatEther(need)})`);
    if (balanceBefore[r] < need) throw new Error(`${r} balance is probably not enough. Top it up (setup_roles_v3.cjs can fund from the EDA wallet).`);
  }

  const results = [];
  const startedAt = new Date().toISOString();
  function save(complete) {
    const out = {
      network: Number(net.chainId) === 11155111 ? 'Sepolia Testnet' : `chainId ${net.chainId}`,
      contractVersion: 'v3 (role-enforced governance)', contractAddress: address,
      startedAt, finishedAt: new Date().toISOString(), complete,
      wallets: Object.fromEntries(Object.entries(W).map(([r, w]) => [r, w.address])),
      partA: { description: 'Same methodology as v2: 20 batches x 5 operations', batchesPlanned: N_BATCHES,
               totalTransactions: results.filter(r => r.part === 'A').length,
               operations: Object.fromEntries(OPS_A.map(op => [op, summarize(results.filter(r => r.part === 'A'), op)])) },
      partB: { description: 'Governance operations added in v3', batchesPlanned: GOV_BATCHES,
               totalTransactions: results.filter(r => r.part === 'B').length,
               operations: Object.fromEntries(OPS_B.map(op => [op, summarize(results.filter(r => r.part === 'B'), op)])) },
      details: results
    };
    fs.writeFileSync(OUT_FILE, JSON.stringify(out, null, 2));
    return out;
  }

  async function timed(part, operation, role, drugName, batchId, sendTx) {
    const t0 = Date.now();
    const tx = await sendTx();
    const receipt = await tx.wait();
    const ms = Date.now() - t0;
    const gasPrice = receipt.gasPrice ?? receipt.effectiveGasPrice ?? 0n;
    const row = {
      part, operation, role, drugName, batchId,
      txHash: receipt.hash, blockNumber: receipt.blockNumber,
      gasUsed: receipt.gasUsed.toString(),
      gasPriceGwei: Number(ethers.formatUnits(gasPrice, 'gwei')),
      feeEth: Number(ethers.formatEther(receipt.gasUsed * gasPrice)),
      confirmationTimeMs: ms
    };
    results.push(row);
    console.log(`  ${operation.padEnd(22)} ${role.padEnd(12)} id=${batchId} | Gas=${row.gasUsed} | ${ms} ms | fee=${row.feeEth.toFixed(8)} ETH`);
    return receipt;
  }

  const baseNames = ['Amoxicillin', 'Ibuprofen', 'Cetirizine', 'Metformin', 'Omeprazole'];
  const name = (prefix, i) => `${prefix}_${baseNames[i % baseNames.length]}_${String(Math.floor(i / baseNames.length) + 1).padStart(2, '0')}`;

  // ===== الجزء A =====
  console.log(`\n===== Part A: ${N_BATCHES} batches x ${OPS_A.length} operations = ${N_BATCHES * OPS_A.length} transactions =====\n`);
  for (let i = 0; i < N_BATCHES; i++) {
    const drugName = name('BenchV3', i);
    const batchId = Number(await C.EDA.nextBatchId());   // نقرا الرقم الحقيقي من العقد
    console.log(`[A ${i + 1}/${N_BATCHES}] ${drugName}`);
    await timed('A', 'createBatch', 'Manufacturer', drugName, batchId, () => C.Manufacturer.createBatch(drugName));
    await timed('A', 'approveBatch', 'EDA', drugName, batchId, () => C.EDA.approveBatch(batchId));
    await timed('A', 'advanceStage', 'Manufacturer', drugName, batchId, () => C.Manufacturer.advanceStage(batchId)); // Manufactured → Shipped، زي v1 وv2
    await timed('A', 'markExpired', 'EDA', drugName, batchId, () => C.EDA.markExpired(batchId));
    await timed('A', 'markDisposed', 'Manufacturer', drugName, batchId, () => C.Manufacturer.markDisposed(batchId));
    save(false);
  }

  // ===== الجزء B =====
  if (GOV_BATCHES > 0) console.log(`\n===== Part B: governance operations on ${GOV_BATCHES} batches =====\n`);
  for (let i = 0; i < GOV_BATCHES; i++) {
    const drugName = name('GovV3', i);
    const batchId = Number(await C.EDA.nextBatchId());
    console.log(`[B ${i + 1}/${GOV_BATCHES}] ${drugName}`);
    // الإنشاء والاعتماد مش جزء من قياس B (اتقاسوا في A)، بس بنسجّلهم كـ setup عشان الشفافية
    await timed('setup', 'createBatch', 'Manufacturer', drugName, batchId, () => C.Manufacturer.createBatch(drugName));
    await timed('setup', 'approveBatch', 'EDA', drugName, batchId, () => C.EDA.approveBatch(batchId));
    // بصمات مستندات تجريبية بنفس طول CID حقيقي من IPFS (CIDv1، 59 حرف) — لأن تكلفة التخزين بتعتمد على الطول
    const cert = fakeCid(`cert-${address}-${batchId}`);
    const evidence = fakeCid(`disposal-${address}-${batchId}`);
    await timed('B', 'ship', 'Manufacturer', drugName, batchId, () => C.Manufacturer.advanceStage(batchId));
    await timed('B', 'storeDocumentHash', 'Manufacturer', drugName, batchId, () => C.Manufacturer.storeDocumentHash(batchId, cert));
    await timed('B', 'receive', 'Distributor', drugName, batchId, () => C.Distributor.advanceStage(batchId));
    await timed('B', 'quarantineBatch', 'EDA', drugName, batchId, () => C.EDA.quarantineBatch(batchId));
    await timed('B', 'releaseQuarantine', 'EDA', drugName, batchId, () => C.EDA.releaseQuarantine(batchId));
    await timed('B', 'deliver', 'Distributor', drugName, batchId, () => C.Distributor.advanceStage(batchId));
    await timed('B', 'markExpired', 'EDA', drugName, batchId, () => C.EDA.markExpired(batchId));
    await timed('B', 'markDisposed', 'Manufacturer', drugName, batchId, () => C.Manufacturer.markDisposed(batchId));
    await timed('B', 'attachDisposalEvidence', 'Manufacturer', drugName, batchId, () => C.Manufacturer.attachDisposalEvidence(batchId, evidence));
    await timed('B', 'recallBatch', 'EDA', drugName, batchId, () => C.EDA.recallBatch(batchId));
    save(false);
  }

  const summary = save(true);
  summary.walletBalanceEth = {};
  for (const r of Object.keys(W)) summary.walletBalanceEth[r] = { before: ethers.formatEther(balanceBefore[r]), after: ethers.formatEther(await provider.getBalance(W[r].address)) };
  fs.writeFileSync(OUT_FILE, JSON.stringify(summary, null, 2));

  console.log('\n===== Summary (Gas Used: Mean | SD  —  Confirmation ms: Mean | Median | SD | P95) =====');
  for (const [label, part, ops] of [['Part A', 'partA', OPS_A], ['Part B', 'partB', OPS_B]]) {
    console.log(label);
    for (const op of ops) {
      const s = summary[part].operations[op];
      if (!s.count) continue;
      console.log(`  ${op.padEnd(22)} Gas ${s.gasUsed.mean} | ${s.gasUsed.stdDev}   —   Time ${s.confirmationTimeMs.mean} | ${s.confirmationTimeMs.median} | ${s.confirmationTimeMs.stdDev} | ${s.confirmationTimeMs.p95}`);
    }
  }
  console.log(`\nSaved ${path.basename(OUT_FILE)}`);
}

main().catch(e => { console.error(e.shortMessage || e.message); process.exitCode = 1; });
