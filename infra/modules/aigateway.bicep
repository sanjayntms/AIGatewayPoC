param name string
param location string
param skuName string = 'Free'
param primaryFoundryId string
param primaryFoundryName string
param primaryFoundryEndpoint string
param secondaryOpenAiId string
param secondaryOpenAiName string
param secondaryOpenAiEndpoint string
param modelName string = 'gpt-4o'
param modelVersion string = '2024-11-20'
param deploymentName string = 'gpt-4o'
param tags object = {}

resource aiGateway 'Microsoft.ApiManagement/aigateways@2026-11-01' = {
  name: name
  location: location
  tags: tags
  identity: {
    type: 'SystemAssigned'
  }
  sku: {
    name: skuName
  }
  properties: {
    disableLocalAuth: false
    publicNetworkAccess: 'Enabled'
  }
}

resource primaryProvider 'Microsoft.ApiManagement/aigateways/modelProviders@2026-11-01' = {
  parent: aiGateway
  name: primaryFoundryName
  properties: {
    displayName: '${primaryFoundryName} (${location})'
    modelProviderType: 'Foundry'
    authentication: {
      managedIdentity: {
        resource: 'https://cognitiveservices.azure.com/'
      }
    }
    foundry: {
      endpoint: {
        url: primaryFoundryEndpoint
      }
      resourceIds: [
        primaryFoundryId
      ]
    }
  }
}

resource primaryModel 'Microsoft.ApiManagement/aigateways/modelProviders/models@2026-11-01' = {
  parent: primaryProvider
  name: deploymentName
  properties: {
    displayName: deploymentName
    providerKind: 'Foundry'
    deployment: {
      modelName: modelName
      modelVersion: modelVersion
      resourceId: '${primaryFoundryId}/deployments/${deploymentName}'
    }
    endpoints: [
      {
        api: 'v1/chat/completions'
        path: '/openai/v1/chat/completions'
      }
      {
        api: 'v1/responses'
        path: '/openai/v1/responses'
      }
    ]
    supportedEndpoints: [
      '/openai/v1/chat/completions'
      '/openai/v1/responses'
    ]
  }
}

resource secondaryProvider 'Microsoft.ApiManagement/aigateways/modelProviders@2026-11-01' = {
  parent: aiGateway
  name: secondaryOpenAiName
  properties: {
    displayName: secondaryOpenAiName
    modelProviderType: 'Foundry'
    authentication: {
      managedIdentity: {
        resource: 'https://cognitiveservices.azure.com/'
      }
    }
    foundry: {
      endpoint: {
        url: secondaryOpenAiEndpoint
      }
      resourceIds: [
        secondaryOpenAiId
      ]
    }
  }
}

resource secondaryModel 'Microsoft.ApiManagement/aigateways/modelProviders/models@2026-11-01' = {
  parent: secondaryProvider
  name: deploymentName
  properties: {
    displayName: deploymentName
    providerKind: 'Foundry'
    deployment: {
      modelName: modelName
      modelVersion: modelVersion
      resourceId: '${secondaryOpenAiId}/deployments/${deploymentName}'
    }
    endpoints: [
      {
        api: 'v1/chat/completions'
        path: '/openai/v1/chat/completions'
      }
      {
        api: 'v1/responses'
        path: '/openai/v1/responses'
      }
    ]
    supportedEndpoints: [
      '/openai/v1/chat/completions'
      '/openai/v1/responses'
    ]
  }
}

resource pocApiKey 'Microsoft.ApiManagement/aigateways/apiKeys@2026-11-01' = {
  parent: aiGateway
  name: 'poc-key'
  properties: {
    displayName: 'poc-key'
    state: 'active'
  }
}

output id string = aiGateway.id
output name string = aiGateway.name
output defaultHostname string = aiGateway.properties.frontend.defaultHostname
output baseUrl string = 'https://${aiGateway.properties.frontend.defaultHostname}/default/models/openai/v1'
output principalId string = aiGateway.identity.principalId
