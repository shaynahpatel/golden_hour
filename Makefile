.PHONY: install dev test eval deploy-agent-engine deploy-cloud-run tf-plan tf-apply

PROJECT_ID ?= $(GOOGLE_CLOUD_PROJECT)
REGION ?= us-central1
SERVICE_NAME ?= golden-hour-agent

install:
	pip install -e ".[dev]"

dev:
	adk web . --trace_to_cloud

test:
	pytest -q

eval:
	adk eval golden_hour eval/golden_cases.evalset.json --config_file_path=eval/test_config.json --print_detailed_results

deploy-agent-engine:
	adk deploy agent_engine \
		--project=$(PROJECT_ID) \
		--region=$(REGION) \
		--display_name="Golden Hour Exercise Ritual Agent" \
		--trace_to_cloud \
		golden_hour

deploy-cloud-run:
	gcloud builds submit --config=cloudbuild.yaml --substitutions=_REGION=$(REGION),_SERVICE_NAME=$(SERVICE_NAME)

tf-plan:
	cd terraform && terraform init && terraform plan -var="project_id=$(PROJECT_ID)" -var="region=$(REGION)"

tf-apply:
	cd terraform && terraform init && terraform apply -var="project_id=$(PROJECT_ID)" -var="region=$(REGION)"
