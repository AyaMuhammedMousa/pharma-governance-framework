import { network } from "hardhat";
import fs from "fs";

// ===================================================================
// إحصائيات: Mean, Median, Standard Deviation, P95
// ===================================================================

function mean(arr) {
  return arr.reduce((sum, v) => sum + v, 0) / arr.length;
}

function median(arr) {
  const sorted = [...arr].sort((a, b) => a - b);
  const mid = Math.floor(sorted.length / 2);
  return sorted.length % 2 === 0
    ? (sorted[mid - 1] + sorted[mid]) / 2
    : sorted[mid];
}

function stdDev(arr) {
  // Sample Standard Deviation (n-1) — الأنسب لتقدير التذبذب من عينة، مش من مجتمع كامل
  const m = mean(arr);
  const variance = arr.reduce((sum, v) => sum + (v - m) ** 2, 0) / (arr.length - 1);
  return Math.sqrt(variance);
}

function percentile95(arr) {
  const sorted = [...arr].sort((a, b) => a - b);
  const index = Math.ceil(0.95 * sorted.length) - 1;
  return sorted[Math.max(0, Math.min(index, sorted.length - 1))];
}

function summarizeOperation(results, operationName) {
  const ops = results.filter(r => r.operation === operationName);
  const gasValues = ops.map(r => Number(r.gasUsed));
  const timeValues = ops.map(r => r.confirmationTimeMs);

  return {
    operation: operationName,
    count: ops.length,
    gasUsed: {
      mean: Math.round(mean(gasValues)),
      median: Math.round(median(gasValues)),
      stdDev: Math.round(stdDev(gasValues)),
      p95: Math.round(percentile95(gasValues))
    },
    confirmationTimeMs: {
      mean: Math.round(mean(timeValues)),
      median: Math.round(median(timeValues)),
      stdDev: Math.round(stdDev(timeValues)),
      p95: Math.round(percentile95(timeValues))
    }
  };
}

// ===================================================================
// السكريبت الرئيسي
// ===================================================================

async function main() {
  const { ethers } = await network.connect();
  const [eda] = await ethers.getSigners();
  const manufacturer = eda; // نفس المحفظة مسجلة كـ EDA ومصنع معتمد في آن واحد

  const contractAddress = process.env.CONTRACT_ADDRESS || "0x1A7e956ed4ce90a7bDA64C5bb81DFF53F7bCe317";
  const DrugTraceability = await ethers.getContractFactory("DrugTraceability");
  const contract = DrugTraceability.attach(contractAddress);

  const results = [];
  const N_BATCHES = 20;

  // أسماء أدوية متكررة بترقيم، عشان نوصل لـ20 دفعة بدون تكرار في المدخلات الفعلية
  const baseNames = ["Amoxicillin", "Ibuprofen", "Cetirizine", "Metformin", "Omeprazole"];
  const drugNames = Array.from({ length: N_BATCHES }, (_, i) =>
    `${baseNames[i % baseNames.length]}_${String(Math.floor(i / baseNames.length) + 1).padStart(2, "0")}`
  );

  console.log(`===== بدء اختبار الأداء على شبكة Sepolia (${N_BATCHES} دفعة) =====\n`);

  for (let i = 0; i < drugNames.length; i++) {
    const drugName = drugNames[i];

    // ===== 1) قراءة رقم الدفعة الحقيقي قبل الإنشاء =====
    // مهم: لا نفترض batchId = i، لأن nextBatchId قد يكون بدأ من رقم أكبر من صفر
    // بسبب دفعات سابقة على نفس العقد من تجارب قبل كده
    const batchId = Number(await contract.nextBatchId());

    // ===== 2) تسجيل دفعة جديدة (createBatch) =====
    const startCreate = Date.now();
    const txCreate = await contract.connect(manufacturer).createBatch(drugName);
    const receiptCreate = await txCreate.wait();
    const endCreate = Date.now();

    results.push({
      operation: "createBatch",
      drugName,
      batchId,
      gasUsed: receiptCreate.gasUsed.toString(),
      confirmationTimeMs: endCreate - startCreate
    });
    console.log(`[${i + 1}/${N_BATCHES}] createBatch (${drugName}, id=${batchId}): `
      + `Gas=${receiptCreate.gasUsed}, Time=${endCreate - startCreate}ms`);

    // ===== 3) الموافقة على الدفعة (approveBatch) — لا تغيّر الـ Stage، منفصلة عنها =====
    const startApprove = Date.now();
    const txApprove = await contract.connect(eda).approveBatch(batchId);
    const receiptApprove = await txApprove.wait();
    const endApprove = Date.now();

    results.push({
      operation: "approveBatch",
      drugName,
      batchId,
      gasUsed: receiptApprove.gasUsed.toString(),
      confirmationTimeMs: endApprove - startApprove
    });
    console.log(`[${i + 1}/${N_BATCHES}] approveBatch (${drugName}, id=${batchId}): `
      + `Gas=${receiptApprove.gasUsed}, Time=${endApprove - startApprove}ms`);

    // ===== 4) تقديم الدفعة مرحلة واحدة (advanceStage): Manufactured → Shipped =====
    // مرة واحدة بس لكل دفعة (مش تكرار)، لأن الـ State Machine بلا رجوع للخلف
    const startAdvance = Date.now();
    const txAdvance = await contract.connect(manufacturer).advanceStage(batchId);
    const receiptAdvance = await txAdvance.wait();
    const endAdvance = Date.now();

    results.push({
      operation: "advanceStage",
      drugName,
      batchId,
      gasUsed: receiptAdvance.gasUsed.toString(),
      confirmationTimeMs: endAdvance - startAdvance
    });
    console.log(`[${i + 1}/${N_BATCHES}] advanceStage (${drugName}, id=${batchId}): `
      + `Gas=${receiptAdvance.gasUsed}, Time=${endAdvance - startAdvance}ms\n`);
  }

  // ===== 5) تلخيص إحصائي لكل عملية: Mean, Median, StdDev, P95 =====
  const summary = {
    network: "Sepolia Testnet",
    contractAddress,
    totalBatches: N_BATCHES,
    totalTransactions: results.length,
    operations: {
      createBatch: summarizeOperation(results, "createBatch"),
      approveBatch: summarizeOperation(results, "approveBatch"),
      advanceStage: summarizeOperation(results, "advanceStage")
    },
    details: results
  };

  console.log("\n===== ملخص إحصائي (Gas Used) =====");
  for (const op of ["createBatch", "approveBatch", "advanceStage"]) {
    const s = summary.operations[op];
    console.log(`${op}: Mean=${s.gasUsed.mean} | Median=${s.gasUsed.median} | `
      + `SD=${s.gasUsed.stdDev} | P95=${s.gasUsed.p95}`);
  }

  console.log("\n===== ملخص إحصائي (Confirmation Time ms) =====");
  for (const op of ["createBatch", "approveBatch", "advanceStage"]) {
    const s = summary.operations[op];
    console.log(`${op}: Mean=${s.confirmationTimeMs.mean} | Median=${s.confirmationTimeMs.median} | `
      + `SD=${s.confirmationTimeMs.stdDev} | P95=${s.confirmationTimeMs.p95}`);
  }

  fs.writeFileSync("benchmark_results.json", JSON.stringify(summary, null, 2));
  console.log("\nتم حفظ النتائج في benchmark_results.json");
}

main().catch((error) => {
  console.error(error);
  process.exitCode = 1;
});