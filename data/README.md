# Data

The three public datasets are not redistributed here. Download them from Kaggle and place them in this folder.

| Dataset | Source | File(s) used |
| --- | --- | --- |
| Vaccine distribution with temperature logging | https://www.kaggle.com/datasets/manankhanna0/vaccine-distribution-with-temperature-logging | raw CSV, cleaned with `analysis/data_prep/prepare_vaccine_sensor_data.py` into `vaccine_sensor_cleaned.csv` |
| Pharma sales data (Zdravković) | https://doi.org/10.34740/kaggle/ds/466126 | `salesdaily.csv` |
| Indian pharmaceutical products (Sharma) | https://doi.org/10.34740/kaggle/ds/7699271 | cleaned with `analysis/data_prep/clean_catalog.py` into `catalog_cleaned_full.csv` |

Note on the vaccine dataset: its 30 batches follow ten route templates (same length, hop sequence and label onset), and its provenance is not documented on Kaggle. Results based on it should be read as within-dataset evidence (see Section 3.2 of the article).
