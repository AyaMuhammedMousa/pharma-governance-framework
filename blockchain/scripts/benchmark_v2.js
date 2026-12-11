import { network } from "hardhat";
import fs from "fs";

// ===================================================================
// benchmark_v2.js — Paper 2 (نوفمبر 2026)
// نفس منهجية benchmark.js (20 دفعة، نفس الإحصائيات)، بس:
//   1) على العقد v2 (فيه الـ Waste Extension) بدل v1
//   2) 5 عمليات لكل دفعة بدل 3: createBatch, approveBatch, advanceStage, markExpired, markDisposed
//      → 100 معاملة إجمالاً
//   3) بيسجّل لكل معاملة: tx hash (عشان أي حد يتأكد على Etherscan) + gas price + الرسوم الفعلية بالـ ETH
//   4) بيحفظ النتايج بعد كل دفعة (لو الشبكة وقعت في النص، اللي اتعمل مايضيعش)
//   5) بيكتب في ملف جديد benchmark_results_v2.json — ملف v1 (benchmark_results.json) مايتلمسش
// ===================================================================

const V2_ADDRESS = "0x35c8fa1d319B6C413afc6244aa19904B95f0D35f";
const OUT_FILE = "benchmark_results_v2.json";
const N_BATCHES = 20;
const OPERATIONS = ["createBatch", "approveBatch", "advanceStage", "markExpired", "markDisposed"];

function mean(arr) { return arr.reduce((s, v) => s + v, 0) / arr.length; }
function median(arr) {
  const s = [...arr].sort((a, b) => a - b); const m = Math.floor(s.length / 2);
  return s.length % 2 === 0 ? (s[m - 1] + s[m]) / 2 : s[m];
}
function stdDev(arr) { // Sample SD (n-1)، نفس v1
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
function summarize(results, op) {
  const ops = results.filter(r => r.operation === op);
  if (ops.length === 0) return { operation: op, count: 0 };
  return {
    operation: op, count: ops.length,
    gasUsed: stats(ops.map(r => Number(r.gasUsed))),
    confirmationTimeMs: stats(ops.map(r => r.confirmationTimeMs)),
    feeEth: { mean: mean(ops.map(r => r.feeEth)), total: ops.reduce((s, r) => s + r.feeEth, 0) }
  };
}

function save(results, contractAddress, startedAt, complete) {
  const summary = {
    network: "Sepolia Testnet",
    contractVersion: "v2 (with WasteStatus extension)",
    contractAddress,
    startedAt, finishedAt: new Date().toISOString(), complete,
    batchesPlanned: N_BATCHES,
    totalTransactions: results.length,
    operations: Object.fromEntries(OPERATIONS.map(op => [op, summarize(results, op)])),
    details: results
  };
  fs.writeFileSync(OUT_FILE, JSON.stringify(summary, null, 2));
  return summary;
}

async function main() {
  const { ethers } = await network.connect();
  const [signer] = await ethers.getSigners();

  // ===== فحوصات أمان قبل ما نصرف أي ETH =====
  // ليه؟ عشان مانكررش لخبطة العناوين بتاعة v1: السكريبت يرفض يشتغل إلا على v2 بالظبط
  const contractAddress = process.env.CONTRACT_ADDRESS;
  if (!contractAddress || contractAddress.toLowerCase() !== V2_ADDRESS.toLowerCase()) {
    throw new Error(`CONTRACT_ADDRESS في .env لازم يكون v2 (${V2_ADDRESS}). القيمة الحالية: ${contractAddress}`);
  }
  const contract = (await ethers.getContractFactory("DrugTraceability")).attach(contractAddress);

  const edaAddress = await contract.eda();
  const isManufacturer = await contract.approvedManufacturers(signer.address);
  if (edaAddress.toLowerCase() !== signer.address.toLowerCase()) throw new Error("المحفظة دي مش الـ EDA على العقد v2");
  if (!isManufacturer) throw new Error("المحفظة دي مش مصنّع معتمد على العقد v2");

  const balanceBefore = await ethers.provider.getBalance(signer.address);
  console.log(`العقد: ${contractAddress} (v2)`);
  console.log(`المحفظة: ${signer.address} | الرصيد قبل: ${ethers.formatEther(balanceBefore)} ETH`);
  console.log(`===== بدء الـ Benchmark: ${N_BATCHES} دفعة × ${OPERATIONS.length} عمليات = ${N_BATCHES * OPERATIONS.length} معاملة =====\n`);

  const baseNames = ["Amoxicillin", "Ibuprofen", "Cetirizine", "Metformin", "Omeprazole"];
  const drugNames = Array.from({ length: N_BATCHES }, (_, i) =>
    `BenchV2_${baseNames[i % baseNames.length]}_${String(Math.floor(i / baseNames.length) + 1).padStart(2, "0")}`);

  const results = [];
  const startedAt = new Date().toISOString();

  // دالة واحدة بتبعت المعاملة وتقيس وقت التأكيد وتسجّل كل التفاصيل
  async function timed(operation, drugName, batchId, sendTx) {
    const t0 = Date.now();
    const tx = await sendTx();
    const receipt = await tx.wait();
    const ms = Date.now() - t0;
    const gasPrice = receipt.gasPrice ?? receipt.effectiveGasPrice ?? 0n;
    const feeWei = receipt.gasUsed * gasPrice;
    const row = {
      operation, drugName, batchId,
      txHash: receipt.hash, blockNumber: receipt.blockNumber,
      gasUsed: receipt.gasUsed.toString(),
      gasPriceGwei: Number(ethers.formatUnits(gasPrice, "gwei")),
      feeEth: Number(ethers.formatEther(feeWei)),
      confirmationTimeMs: ms
    };
    results.push(row);
    console.log(`  ${operation.padEnd(13)} id=${batchId} | Gas=${row.gasUsed} | ${ms} ms | fee=${row.feeEth.toFixed(8)} ETH`);
  }

  for (let i = 0; i < N_BATCHES; i++) {
    const drugName = drugNames[i];
    // نفس تصحيح v1: نقرا الرقم الحقيقي من العقد، مانفترضش batchId = i
    const batchId = Number(await contract.nextBatchId());
    console.log(`[${i + 1}/${N_BATCHES}] ${drugName}`);

    await timed("createBatch", drugName, batchId, () => contract.createBatch(drugName));
    await timed("approveBatch", drugName, batchId, () => contract.approveBatch(batchId));
    // مرة واحدة Manufactured → Shipped، زي v1 بالظبط (عشان المقارنة تبقى عادلة)
    await timed("advanceStage", drugName, batchId, () => contract.advanceStage(batchId));
    await timed("markExpired", drugName, batchId, () => contract.markExpired(batchId));
    await timed("markDisposed", drugName, batchId, () => contract.markDisposed(batchId));

    save(results, contractAddress, startedAt, false); // حفظ بعد كل دفعة
    console.log("");
  }

  const balanceAfter = await ethers.provider.getBalance(signer.address);
  const summary = save(results, contractAddress, startedAt, true);
  summary.walletBalanceEth = { before: ethers.formatEther(balanceBefore), after: ethers.formatEther(balanceAfter) };
  fs.writeFileSync(OUT_FILE, JSON.stringify(summary, null, 2));

  console.log("===== ملخص (Gas Used: Mean | SD  —  Confirmation ms: Mean | Median | SD | P95) =====");
  for (const op of OPERATIONS) {
    const s = summary.operations[op];
    console.log(`${op.padEnd(13)} Gas ${s.gasUsed.mean} | ${s.gasUsed.stdDev}   —   Time ${s.confirmationTimeMs.mean} | `
      + `${s.confirmationTimeMs.median} | ${s.confirmationTimeMs.stdDev} | ${s.confirmationTimeMs.p95}`);
  }
  console.log(`\nالرصيد بعد: ${ethers.formatEther(balanceAfter)} ETH`);
  console.log(`تم حفظ النتائج في ${OUT_FILE}`);
}

main().catch((error) => { console.error(error); process.exitCode = 1; });
