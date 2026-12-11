// ===================================================================
// integrated_setup_v3.cjs — Paper 2 revision (ديسمبر 2026): تجهيز دفعة للسيناريو المتكامل
//
// بيعمل دفعة لقاح جديدة على العقد v3 بالأدوار الحقيقية، ويوصّلها لحد ما الموزّع يستلمها ويخزّنها:
//   المصنّع ينشئ → الهيئة تعتمد → المصنّع يشحن → الموزّع يستلم (يبقى custodian)
// بعدها integrated_scenario.py بيعيد قراءات الحساسات، والموديل بيتوقع، ولو فيه excursion
// الهيئة بتحجز الدفعة عن طريق الـ backend.
//
// التشغيل (من فولدر blockchain):  node scripts/integrated_setup_v3.cjs
// النتيجة: integrated_setup_v3.json (رقم الدفعة + الـ tx hashes)
// المفاتيح بتتقري من .env بس ومابتتطبعش.
// ===================================================================
require('dotenv').config();
const fs = require('fs');
const path = require('path');
const { ethers } = require('ethers');

const ROOT = path.join(__dirname, '..');
const OUT_FILE = path.join(ROOT, 'integrated_setup_v3.json');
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
    Distributor: wallet(process.env.DISTRIBUTOR_PRIVATE_KEY, provider)
  };
  const { abi } = JSON.parse(fs.readFileSync(path.join(ROOT, 'artifacts', 'contracts', 'DrugTraceability.sol', 'DrugTraceability.json'), 'utf-8'));
  const C = Object.fromEntries(Object.entries(W).map(([r, w]) => [r, new ethers.Contract(address, abi, w)]));

  const steps = [];
  async function step(label, role, fn) {
    const tx = await fn(C[role]);
    const r = await tx.wait();
    steps.push({ label, role, txHash: r.hash, blockNumber: r.blockNumber, gasUsed: r.gasUsed.toString() });
    console.log(`  ✓ ${label.padEnd(34)} ${role.padEnd(12)} tx ${r.hash}`);
  }

  console.log('\n===== Integrated scenario: preparing a vaccine batch held by the distributor =====');
  const id = Number(await C.EDA.nextBatchId());
  await step(`Create batch #${id} (vaccine lot)`, 'Manufacturer', c => c.createBatch('Vaccine lot (cold-chain replay)'));
  await step('Approve batch', 'EDA', c => c.approveBatch(id));
  await step('Ship (Manufactured → Shipped)', 'Manufacturer', c => c.advanceStage(id));
  await step('Receive (Shipped → Received)', 'Distributor', c => c.advanceStage(id));

  const s = await C.EDA.getBatchStatus(id);
  fs.writeFileSync(OUT_FILE, JSON.stringify({
    contractAddress: address, chainId: dep.chainId, batchId: id, generatedAt: new Date().toISOString(),
    wallets: { EDA: W.EDA.address, Manufacturer: W.Manufacturer.address, Distributor: W.Distributor.address },
    steps, stateAfterSetup: { stage: Number(s.stage), approved: s.approved, quarantined: s.isQuarantined, custodian: s.currentCustodian }
  }, null, 2));
  console.log(`\nBatch #${id} is now Received and held by the distributor. Saved ${path.basename(OUT_FILE)}`);
  console.log('Next: start the backend, then run integrated_scenario.py');
}

main().catch(e => { console.error(e.shortMessage || e.message); process.exitCode = 1; });
