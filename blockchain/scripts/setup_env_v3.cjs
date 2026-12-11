// setup_env_v3.js — بيجهّز محافظ وtokens منفصلة لكل دور جوه .env (مرة واحدة)
// التشغيل:  node scripts/setup_env_v3.cjs
// بيضيف للـ .env (لو مش موجودين بس، ومابيغيّرش أي سطر موجود):
//   MANUFACTURER_PRIVATE_KEY, DISTRIBUTOR_PRIVATE_KEY   (محافظ جديدة عشوائية، للاختبار على Sepolia بس)
//   EDA_API_TOKEN, MANUFACTURER_API_TOKEN, DISTRIBUTOR_API_TOKEN   (32 بايت عشوائي، hex)
// الهيئة بتفضل نفس محفظتك الحالية (PRIVATE_KEY) لأنها هي اللي هتنشر العقد.
// بيطبع العناوين بس، عمره ما بيطبع مفتاح أو token. ماترفعيش .env في أي مكان.
const fs = require('fs');
const path = require('path');
const crypto = require('crypto');
const { ethers } = require('ethers');

const envPath = path.join(process.cwd(), '.env');
if (!fs.existsSync(envPath)) { console.error('.env not found in the current folder. Run this from the project folder.'); process.exit(1); }
let env = fs.readFileSync(envPath, 'utf-8');
const has = name => new RegExp(`^\\s*${name}\\s*=\\s*\\S`, 'm').test(env);

const additions = [];
for (const name of ['MANUFACTURER_PRIVATE_KEY', 'DISTRIBUTOR_PRIVATE_KEY']) {
  if (has(name)) { console.log(`${name}: already set (kept)`); continue; }
  const w = ethers.Wallet.createRandom();
  additions.push(`${name}=${w.privateKey}`);
  console.log(`${name}: created new wallet ${w.address}`);
}
for (const name of ['EDA_API_TOKEN', 'MANUFACTURER_API_TOKEN', 'DISTRIBUTOR_API_TOKEN']) {
  if (has(name)) { console.log(`${name}: already set (kept)`); continue; }
  additions.push(`${name}=${crypto.randomBytes(32).toString('hex')}`);
  console.log(`${name}: created`);
}

if (additions.length) {
  fs.copyFileSync(envPath, envPath + '.bak');   // نسخة احتياطية قبل أي تعديل
  if (!env.endsWith('\n')) env += '\n';
  env += `\n# ---- v3 role wallets and tokens (added ${new Date().toISOString().slice(0, 10)}) ----\n` + additions.join('\n') + '\n';
  fs.writeFileSync(envPath, env, { mode: 0o600 });
  console.log(`\nAdded ${additions.length} line(s) to .env (backup: .env.bak).`);
} else {
  console.log('\nNothing to add.');
}
console.log('Make sure .env and .env.bak are listed in .gitignore.');
