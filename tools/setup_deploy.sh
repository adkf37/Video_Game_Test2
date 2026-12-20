#!/usr/bin/env bash
# One-time setup from a Google Cloud Shell signed in as the game's administrator.
# No changes to the active project, service traffic, source repo or website.
set -euo pipefail
project=dogsled-kart-af-20261114
number=439446327091
region=us-central1
service=dogsled-kart
runtime="dogsled-host@$project.iam.gserviceaccount.com"
deployer="dogsled-deploy@$project.iam.gserviceaccount.com"
member="serviceAccount:$deployer"
pool=dogsled-github
provider=game-main

gc() { gcloud --project="$project" "$@"; }
if [[ "$(gc projects describe "$project" --format='value(projectNumber)')" != "$number" ]]; then
  echo "Cannot verify game project. Check the active account." >&2
  exit 1
fi
if [[ "$(gc run services describe "$service" --region="$region" --format='value(spec.template.spec.serviceAccountName)')" != "$runtime" ]]; then
  echo "Unexpected runtime identity. Inspect the game service before proceeding." >&2
  exit 1
fi
gc artifacts repositories describe cloud-run-source-deploy --location="$region" --format='value(name)'
gc services enable iam.googleapis.com iamcredentials.googleapis.com sts.googleapis.com cloudresourcemanager.googleapis.com
if ! gc iam service-accounts describe "$deployer" --format='value(email)' 2>/dev/null; then
  gc iam service-accounts create dogsled-deploy --display-name="Dogsled Kart deployments"
fi
if ! gc iam workload-identity-pools describe "$pool" --location=global --format='value(name)' 2>/dev/null; then
  gc iam workload-identity-pools create "$pool" --location=global --display-name="Dogsled Kart GitHub"
fi
providers() {
  gc iam workload-identity-pools providers "$@" --location=global --workload-identity-pool="$pool"
}
condition="assertion.repository_owner_id == '44213334' && assertion.repository_id == '1152990036' && assertion.ref == 'refs/heads/main' && assertion.workflow_ref == 'adkf37/Video_Game_Test2/.github/workflows/dogsled-web.yml@refs/heads/main' && assertion.event_name in ['push','workflow_dispatch']"
if ! providers describe "$provider" --format='value(name)' 2>/dev/null; then
  providers create-oidc "$provider" --issuer-uri=https://token.actions.githubusercontent.com \
    --attribute-mapping='google.subject=assertion.sub,attribute.repository_id=assertion.repository_id' \
    --attribute-condition="$condition"
fi
providers list --format=json | python3 -c '
import json,sys
all_providers = json.load(sys.stdin)
if len(all_providers) != 1:
    sys.exit("Unexpected providers in game pool. Check before granting access.")
p = all_providers[0]
if (not p["name"].endswith("/providers/game-main")
    or p.get("disabled")
    or p.get("oidc",{}).get("issuerUri","").rstrip("/") != "https://token.actions.githubusercontent.com"
    or p.get("attributeCondition") != sys.argv[1]
    or p.get("attributeMapping",{}).get("attribute.repository_id") != "assertion.repository_id"):
    sys.exit("Unexpected provider configuration. Check before granting access.")
' "$condition"
gc artifacts repositories add-iam-policy-binding cloud-run-source-deploy --location="$region" \
  --member="$member" --role=roles/artifactregistry.writer --format=none
gc run services add-iam-policy-binding "$service" --region="$region" \
  --member="$member" --role=roles/run.developer --format=none
gc iam service-accounts add-iam-policy-binding "$runtime" \
  --member="$member" --role=roles/iam.serviceAccountUser --format=none
gc iam service-accounts add-iam-policy-binding "$deployer" \
  --member="principalSet://iam.googleapis.com/projects/$number/locations/global/workloadIdentityPools/$pool/attribute.repository_id/1152990036" \
  --role=roles/iam.workloadIdentityUser --format=none
echo "Dogsled Kart deployment access configured. Allow a few minutes for IAM propagation."
