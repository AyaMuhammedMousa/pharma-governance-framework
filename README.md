# Governance-Aware AI–Blockchain–IoT Framework for Pharmaceutical Supply Chains

Code, smart contracts and result files for the article:

> Moussa, A.M.; Saleh, S.A.F.; El Tayeb, S.H.; Mostafa, A.M. *Digital Transformation of Pharmaceutical Supply Chains: Implementation and Empirical Evaluation of a Governance-Aware AI–Blockchain–IoT Framework.* Submitted to *Systems* (MDPI), 2026.

The repository holds the proof of concept evaluated in the article: a Solidity contract for batch traceability with role-enforced governance, a backend and dashboard, the analytical modules (cold-chain excursion detection, demand forecasting, alternative selection), and every script and result file behind the numbers reported in the article.

## Deployed contracts (Ethereum Sepolia)

| Version | Address | Role in the article |
| --- | --- | --- |
| v1 | `0xaB9cFDBff1c309fB66b65943e3D9523D626522Db` | Pre-upgrade gas reference |
| v2 | `0x35c8fa1d319B6C413afc6244aa19904B95f0D35f` | Baseline: benchmark, scenarios, governance assessment |
| v3 | `0x4A11099EbAb8e4a1A90C714f160C124894623FDD` | Revised artefact; source verified on [Sepolia Etherscan](https://sepolia.etherscan.io/address/0x4A11099EbAb8e4a1A90C714f160C124894623FDD#code), Blockscout and Sourcify |

Every benchmark and scenario transaction is listed with its hash in `blockchain/results/`, so each measurement can be checked on the public chain.

## Repository layout

```
blockchain/        Hardhat 3 project
  contracts/       DrugTraceability.sol (v3)
  archive_v2/      v2 contract, its unit tests and the wrong-party tests (Table S5)
  test/            v3 unit tests (30)
  scripts/         deployment, role setup, benchmarks (v1, v2, v3), scenarios, integrated scenario setup
  results/         benchmark and scenario results with transaction hashes
backend/           Express REST API and English dashboard (public/index_en.html)
ipfs/              certificate upload to IPFS (Pinata)
analysis/          evaluation scripts, grouped by component
  data_prep/       cleaning of the vaccine and catalogue datasets
  anomaly/         excursion detection: baselines, grouped CV, ablation, leave-one-route-out
  forecasting/     rolling-origin evaluation, eight ATC categories, Diebold–Mariano with Holm adjustment
  alternatives/    audit of the initial scorer and the redesigned module
  integration/     integrated scenario (live scoring -> regulator quarantine) and the all-routes replay
  governance/      Governance Enforcement Index (GEI)
  blockchain/      benchmark analysis and cost estimates
figures/           scripts that draw the article's figures
results/           result files (JSON) reported in the article and its supplementary tables
data/              where to download the three public datasets
```

## Where each result comes from

| Article | Script | Result file |
| --- | --- | --- |
| Table 5, Figs. 2–4 (excursion detection) | `analysis/anomaly/anomaly_levelB.py`, `train_evaluate_anomaly_supervised.py` | `results/anomaly_levelB.json` |
| Table 6, leave-one-route-out (Section 5.1) | `analysis/anomaly/anomaly_ablation.py` | `results/anomaly_ablation.json` |
| Fig. 5, Table S2 (N02BE) | `analysis/forecasting/forecast_levelB.py` | `results/forecast_levelB.json` |
| Table 7, Fig. 6 (eight categories) | `analysis/forecasting/forecast_category.py`, `forecast_8cat_summary.py` | `results/forecast_by_category/`, `results/forecast_8cat_summary.json` |
| Holm-adjusted Diebold–Mariano tests (Table S3) | `analysis/forecasting/forecast_dm_holm.py` | `results/forecast_dm_holm.json` |
| Figs. 7–8 (alternative selection) | `analysis/alternatives/similarity_levelC.py`, `alternatives_v2.py` | `results/similarity_levelC.json` |
| Tables 8–9, Fig. 10 (gas, cost, latency) | `blockchain/scripts/benchmark*.{js,cjs}`, `analysis/blockchain/bench_v2_analysis.py` | `blockchain/results/benchmark_results*.json`, `results/bench_v2_analysis.json` |
| Scenarios 1–3, Table S1 | `blockchain/scripts/scenarios_v3.cjs` | `blockchain/results/scenarios_v3_results.json` |
| Scenario 4, Fig. 12a | `blockchain/scripts/integrated_setup_v3.cjs`, `analysis/integration/integrated_scenario.py` | `results/integrated_v3_results.json` |
| All-routes replay, Fig. 12b, Table S4 | `analysis/integration/integrated_replay_all_routes.py` | `results/integrated_all_routes.json` |
| Table 10, GEI | `analysis/governance/gei.py`, `blockchain/archive_v2/v2_wrong_party.test.js` | `results/gei.json`, `results/v2_wrong_party_results.json` |
| Static analysis | Slither 0.11.6 | `results/slither_v2_summary.json`, `results/slither_v3_summary.json` |

## Reproducing the results

Software used: Python 3.11 (pandas, numpy, scikit-learn, statsmodels, prophet 1.5.0, matplotlib), Node.js 20+, Hardhat 3, ethers 6, Solidity 0.8.28. All stochastic steps use seed 42.

**Analytical results** (no blockchain needed):

```bash
python3 -m venv venv && source venv/bin/activate
pip install pandas numpy scikit-learn statsmodels prophet matplotlib scipy
# download the datasets into data/ (see data/README.md), then for example:
python3 analysis/anomaly/anomaly_ablation.py data/vaccine_sensor_cleaned.csv results/anomaly_ablation.json
python3 analysis/integration/integrated_replay_all_routes.py data/vaccine_sensor_cleaned.csv results/integrated_all_routes.json
python3 analysis/forecasting/forecast_category.py data/salesdaily.csv results/forecast_by_category/N02BE.json N02BE
python3 analysis/forecasting/forecast_dm_holm.py results/forecast_by_category results/forecast_dm_holm.json
python3 analysis/governance/gei.py results/gei.json
```

Each script states its arguments in its first lines.

**Contract tests** (local, no funds needed):

```bash
cd blockchain && npm install
npx hardhat test                      # v3: 30 unit tests
```

The v2 wrong-party tests run against `archive_v2/DrugTraceability_v2.sol` (rename the contract to `DrugTraceabilityV2` in a separate Hardhat project, as described at the top of the test file).

**On Sepolia** (needs test ETH): copy `blockchain/.env.example` to `.env`, fill it in, then run `scripts/deploy_v3.cjs`, `setup_roles_v3.cjs`, `benchmark_v3.cjs` and `scenarios_v3.cjs` with `node`. Gas figures depend on the protocol version: the article's figures were measured after the Glamsterdam upgrade on Sepolia (6 October 2026).

**Backend and dashboard**: copy `backend/.env.example` to `.env`, then `cd backend && npm install && node server.js`, and open `http://localhost:3000/index_en.html`.

## Security note

No private key, API key or token is stored in this repository. All secrets are read from `.env` files, which are excluded by `.gitignore`. The keys used in the study controlled test-network accounts only.

## Licence

Code: MIT (see `LICENSE`). The datasets keep the licences of their Kaggle sources.
