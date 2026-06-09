# Services

| Service | Purpose |
|---------|---------|
| [`mailback/`](mailback/) | Gmail download pipeline, local S3 sync + extract, SQLite storage |
| [`ingestion/`](ingestion/) | Staged warehouse ingestion from mailback reports into `data/ingestion/warehouse.db` |
| [`AWS-Lambda-Service/`](AWS-Lambda-Service/) | Lambda handler and `requirements.txt` (build zip via [`scripts/package_lambda_linux.sh`](../scripts/package_lambda_linux.sh)) |

Local mailback ops: [`../scripts/README.md`](../scripts/README.md).
