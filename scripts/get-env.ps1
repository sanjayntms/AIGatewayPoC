<#
.SYNOPSIS
    Populates .env from the deployed azd environment and retrieves the AI Gateway poc-key secret.
#>
$ErrorActionPreference = "Stop"

$rg = azd env get-value AZURE_RESOURCE_GROUP
$gwName = azd env get-value AIGATEWAY_NAME
$baseUrl = azd env get-value AIGATEWAY_BASE_URL
$model = azd env get-value AIGATEWAY_MODEL

if (-not $rg -or -not $gwName) {
    Write-Error "Missing azd environment values. Run 'azd up' first."
    exit 1
}

$subId = az account show --query id -o tsv
$uri = "https://management.azure.com/subscriptions/$subId/resourceGroups/$rg/providers/Microsoft.ApiManagement/aigateways/$gwName/apiKeys/poc-key/listSecrets?api-version=2026-11-01"
$primaryKey = az rest --method post --uri $uri --query primaryKey -o tsv

$foundryName = azd env get-value EXISTING_FOUNDRY_NAME 2>$null
if (-not $foundryName) { $foundryName = "ntmsai" }
$directKey = az cognitiveservices account keys list -n $foundryName -g $rg --subscription $subId --query key1 -o tsv

@"
AIGATEWAY_BASE_URL=$baseUrl
AIGATEWAY_API_KEY=$primaryKey
AIGATEWAY_MODEL=$model

DIRECT_AZURE_OPENAI_ENDPOINT=https://$foundryName.openai.azure.com/
DIRECT_AZURE_OPENAI_API_KEY=$directKey
DIRECT_AZURE_OPENAI_DEPLOYMENT=gpt-4o
DIRECT_AZURE_OPENAI_API_VERSION=2024-10-21
"@ | Set-Content -Path ".env" -Encoding UTF8

Write-Host ".env written successfully for AI Gateway: $gwName" -ForegroundColor Green
