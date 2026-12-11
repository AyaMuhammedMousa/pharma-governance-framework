// setup_roles_v3.js — بعد النشر: الهيئة تعتمد المصنّع والموزّع، وتحوّل لهم ETH قليل لرسوم المعاملات
// التشغيل:  node scripts/setup_roles_v3.cjs
// بيقرأ من .env: SEPOLIA_RPC_URL, CONTRACT_ADDRESS_V3, EDA_PRIVATE_KEY|PRIVATE_KEY,
//               MANUFACTURER_PRIVATE_KEY, DISTRIBUTOR_PRIVATE_KEY
// اختياري: FUND_MANUFACTURER_ETH (افتراضي 0.06) و FUND_DISTRIBUTOR_ETH (افتراضي 0.015)
// السكربت idempotent: لو الدور معتمد أو الرصيد كفاية، مابيعملش حاجة تاني.
require('dotenv').config();
const fs = require('fs');
const path = require('path');
const { ethers } = require('ethers');

const wallet = (raw, provider) => new ethers.Wallet(raw.trim().startsWith('0x') ? raw.trim() : '0x' + raw.trim(), provider);

async function main() {
  const need = ['SEPOLIA_RPC_URL', 'CONTRACT_ADDRESS_V3', 'MANUFACTURER_PRIVATE_KEY', 'DISTRIBUTOR_PRIVATE_KEY'];
  for (const n of need) if (!(process.env[n] || '').trim()) throw new Error(`${n} is missing in .env`);
  const edaKey = process.env.EDA_PRIVATE_KEY || process.env.PRIVATE_KEY;
  if (!edaKey) throw new Error('EDA_PRIVATE_KEY (or PRIVATE_KEY) is missing in .env');

  const provider = new ethers.JsonRpcProvider(process.env.SEPOLIA_RPC_URL, undefined, { cacheTimeout: -1 });
  const eda = wallet(edaKey, provider);
  const mfr = wallet(process.env.MANUFACTURER_PRIVATE_KEY, provider);
  const dist = wallet(process.env.DISTRIBUTOR_PRIVATE_KEY, provider);
  if (new Set([eda.address, mfr.address, dist.address]).size !== 3) throw new Error('EDA, manufacturer and distributor must be three different wallets');

  const { abi } = JSON.parse(fs.readFileSync(path.join(__dirname, '..', 'artifacts', 'contracts', 'DrugTraceability.sol', 'DrugTraceability.json'), 'utf-8'));
  // NonceManager: بيعدّ الـ nonce محليًا، عشان المعاملات المتتالية من نفس المحفظة ماتاخدش nonce مستخدم
  const edaSigner = new ethers.NonceManager(eda);
  const c = new ethers.Contract(process.env.CONTRACT_ADDRESS_V3.trim(), abi, edaSigner);
  const onChainEda = await c.eda();
  if (onChainEda.toLowerCase() !== eda.address.toLowerCase()) throw new Error('The EDA key in .env is not the EDA of this contract');

  console.log(`EDA          ${eda.address}`);
  console.log(`Manufacturer ${mfr.address}`);
  console.log(`Distributor  ${dist.address}`);

  if (!(await c.approvedManufacturers(mfr.address))) {
    const r = await (await c.approveManufacturer(mfr.address)).wait();
    console.log(`approveManufacturer  tx ${r.hash}  gas ${r.gasUsed}`);
  } else console.log('Manufacturer already approved');
  if (!(await c.approvedDistributors(dist.address))) {
    const r = await (await c.approveDistributor(dist.address)).wait();
    console.log(`approveDistributor   tx ${r.hash}  gas ${r.gasUsed}`);
  } else console.log('Distributor already approved');

  for (const [w, name, envName, def] of [[mfr, 'Manufacturer', 'FUND_MANUFACTURER_ETH', '0.06'], [dist, 'Distributor', 'FUND_DISTRIBUTOR_ETH', '0.015']]) {
    const target = ethers.parseEther((process.env[envName] || def).trim());
    const bal = await provider.getBalance(w.address);
    if (bal >= target) { console.log(`${name} balance ${ethers.formatEther(bal)} ETH (enough)`); continue; }
    const r = await (await edaSigner.sendTransaction({ to: w.address, value: target - bal })).wait();
    console.log(`Funded ${name} with ${ethers.formatEther(target - bal)} ETH  tx ${r.hash}`);
  }
  console.log(`EDA balance now: ${ethers.formatEther(await provider.getBalance(eda.address))} ETH`);
}

main().catch(e => { console.error(e.shortMessage || e.message); process.exit(1); });
