// deploy_v3.js — نشر عقد DrugTraceability v3
// التشغيل:  node scripts/deploy_v3.cjs
// بيقرأ من .env:  SEPOLIA_RPC_URL  و  EDA_PRIVATE_KEY (أو PRIVATE_KEY القديم)
// اللي بينشر العقد بيبقى هو الهيئة (eda) — ده جزء من التصميم (constructor).
// المفاتيح بتتقري من .env بس، ومابتتطبعش.
require('dotenv').config();
const fs = require('fs');
const path = require('path');
const { ethers } = require('ethers');

async function main() {
  const rpc = (process.env.SEPOLIA_RPC_URL || '').trim();
  const rawKey = (process.env.EDA_PRIVATE_KEY || process.env.PRIVATE_KEY || '').trim();
  if (!rpc || !rawKey) throw new Error('SEPOLIA_RPC_URL and EDA_PRIVATE_KEY (or PRIVATE_KEY) are required in .env');

  const artifactPath = path.join(__dirname, '..', 'artifacts', 'contracts', 'DrugTraceability.sol', 'DrugTraceability.json');
  const { abi, bytecode } = JSON.parse(fs.readFileSync(artifactPath, 'utf-8'));
  // تأكد إن الـ artifact هو v3 فعلًا (فيه الدوال الجديدة) قبل ما نصرف ETH
  for (const fn of ['recallBatch', 'approveDistributor', 'getStageActors', 'verifyDocument']) {
    if (!abi.some(x => x.type === 'function' && x.name === fn)) throw new Error(`Artifact is not v3 (missing ${fn}). Run: npx hardhat compile`);
  }

  const provider = new ethers.JsonRpcProvider(rpc, undefined, { cacheTimeout: -1 });
  const eda = new ethers.Wallet(rawKey.startsWith('0x') ? rawKey : '0x' + rawKey, provider);
  const net = await provider.getNetwork();
  const bal = await provider.getBalance(eda.address);
  console.log(`Network chainId: ${net.chainId}`);
  console.log(`Deployer (EDA): ${eda.address}  balance: ${ethers.formatEther(bal)} ETH`);

  const factory = new ethers.ContractFactory(abi, bytecode, eda);
  const contract = await factory.deploy();
  const receipt = await contract.deploymentTransaction().wait();
  const address = await contract.getAddress();
  console.log(`DrugTraceability v3 deployed at: ${address}`);
  console.log(`Deployment tx: ${receipt.hash}  gasUsed: ${receipt.gasUsed}`);

  fs.writeFileSync(path.join(__dirname, '..', 'deployment_v3.json'), JSON.stringify({
    contract: 'DrugTraceability v3', address, chainId: Number(net.chainId), eda: eda.address,
    deploymentTx: receipt.hash, gasUsed: receipt.gasUsed.toString(), blockNumber: receipt.blockNumber,
    deployedAt: new Date().toISOString()
  }, null, 2));
  console.log('Saved deployment_v3.json. Next: put CONTRACT_ADDRESS_V3=' + address + ' in .env');
}

main().catch(e => { console.error(e.shortMessage || e.message); process.exit(1); });
