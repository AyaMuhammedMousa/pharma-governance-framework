const fs = require('fs');
const path = require('path');
const axios = require('axios');
require('dotenv').config({ path: '../blockchain/.env' });

const PINATA_JWT = process.env.PINATA_JWT;

// ===== 1. دالة لرفع ملف JSON على IPFS =====
async function uploadJSONToIPFS(jsonData, name) {
  const url = 'https://api.pinata.cloud/pinning/pinJSONToIPFS';

  try {
    const response = await axios.post(
      url,
      {
        pinataContent: jsonData,
        pinataMetadata: { name: name },
      },
      {
        headers: {
          Authorization: `Bearer ${PINATA_JWT}`,
          'Content-Type': 'application/json',
        },
      }
    );

    const ipfsHash = response.data.IpfsHash;
    console.log('تم رفع الملف بنجاح على IPFS!');
    console.log('IPFS Hash:', ipfsHash);
    console.log('رابط الملف:', `https://gateway.pinata.cloud/ipfs/${ipfsHash}`);

    return ipfsHash;
  } catch (error) {
    console.error('حصل خطأ أثناء الرفع:', error.response?.data || error.message);
  }
}

// ===== 2. مثال: رفع بيانات دفعة دواء تجريبية (زي شهادة جودة) =====
async function main() {
  const sampleBatchDocument = {
    batchId: 0,
    drugName: 'Paracetamol',
    manufacturer: 'PharmaCo A',
    qualityCheckDate: new Date().toISOString(),
    qualityCheckResult: 'Passed',
    inspector: 'QC Team A',
    notes: 'تمت مطابقة الدفعة لمعايير الجودة المطلوبة',
  };

  await uploadJSONToIPFS(sampleBatchDocument, 'batch-0-quality-certificate');
}

main();