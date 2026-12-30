targetScope = 'resourceGroup'

@minLength(1)
@maxLength(64)
@description('Name of the azd environment used to generate a short unique hash for new resources.')
param environmentName string

@minLength(1)
@description('Primary Azure region (matches foundry-rg).')
param location string = resourceGroup().location

@description('Secondary Azure region for failover Azure OpenAI backend.')
param secondaryLocation string = 'eastus2'

@description('Existing Azure AI Foundry (AIServices) account name in this resource group.')
param existingFoundryName string = 'ntmsai'

@description('AI Gateway SKU name. Defaults to Free tier.')
@allowed([
  'Free'
  'Standard'
])
param aiGatewaySku string = 'Free'

@description('Azure OpenAI model name deployed on ntmsai and secondary failover.')
param openAiModelName string = 'gpt-4o'

@description('Azure OpenAI model version.')
param openAiModelVersion string = '2024-11-20'

@description('Azure OpenAI deployment name.')
param openAiDeploymentName string = 'gpt-4o'

@description('Secondary Azure OpenAI deployment capacity (in thousands of TPM).')
param secondaryOpenAiCapacity int = 20

var resourceToken = toLower(uniqueString(subscription().id, resourceGroup().id, environmentName))
var tags = {
  'azd-env-name': environmentName
  workload: 'azure-ai-gateway-poc'
}

// Reference existing Azure AI Foundry (ntmsai)
resource existingFoundry 'Microsoft.CognitiveServices/accounts@2024-10-01' existing = {
  name: existingFoundryName
}

// Secondary Azure OpenAI for failover / multi-provider routing
module openAiSecondary 'modules/openai.bicep' = {
  name: 'openai-secondary-deployment'
  params: {
    name: 'aoai-sec-${resourceToken}'
    location: secondaryLocation
    deploymentName: openAiDeploymentName
    modelName: openAiModelName
    modelVersion: openAiModelVersion
    capacity: secondaryOpenAiCapacity
    tags: tags
  }
}

// Standalone Azure AI Gateway (Free tier by default, no APIM instance)
module aiGateway 'modules/aigateway.bicep' = {
  name: 'aigateway-deployment'
  params: {
    name: 'aigw-${resourceToken}'
    location: location
    skuName: aiGatewaySku
    primaryFoundryId: existingFoundry.id
    primaryFoundryName: existingFoundry.name
    primaryFoundryEndpoint: existingFoundry.properties.endpoint
    secondaryOpenAiId: openAiSecondary.outputs.id
    secondaryOpenAiName: openAiSecondary.outputs.name
    secondaryOpenAiEndpoint: openAiSecondary.outputs.endpoint
    modelName: openAiModelName
    modelVersion: openAiModelVersion
    deploymentName: openAiDeploymentName
    tags: tags
  }
}

module rbac 'modules/rbac.bicep' = {
  name: 'rbac-deployment'
  params: {
    apimPrincipalId: aiGateway.outputs.principalId
    primaryFoundryName: existingFoundry.name
    secondaryOpenAiName: openAiSecondary.outputs.name
  }
}

output AZURE_RESOURCE_GROUP string = resourceGroup().name
output AIGATEWAY_NAME string = aiGateway.outputs.name
output AIGATEWAY_BASE_URL string = aiGateway.outputs.baseUrl
output AIGATEWAY_MODEL string = '${existingFoundry.name}/${openAiDeploymentName}'
output PRIMARY_OPENAI_ENDPOINT string = 'https://${existingFoundry.name}.openai.azure.com/'
output SECONDARY_OPENAI_ENDPOINT string = openAiSecondary.outputs.endpoint
