param name string
param location string
param skuName string
param publisherEmail string
param publisherName string
param appInsightsId string
param appInsightsInstrumentationKey string
param primaryOpenAiEndpoint string
param secondaryOpenAiEndpoint string
param contentSafetyEndpoint string
param tokensPerMinute int
param tokenQuota int
param tags object = {}

resource apim 'Microsoft.ApiManagement/service@2024-05-01' = {
  name: name
  location: location
  tags: tags
  sku: {
    name: skuName
    capacity: 1
  }
  identity: {
    type: 'SystemAssigned'
  }
  properties: {
    publisherEmail: publisherEmail
    publisherName: publisherName
  }
}

// Application Insights Logger for llm-emit-token-metric and diagnostics
resource appInsightsLogger 'Microsoft.ApiManagement/service/loggers@2024-05-01' = {
  parent: apim
  name: 'appinsights-logger'
  properties: {
    loggerType: 'applicationInsights'
    resourceId: appInsightsId
    credentials: {
      instrumentationKey: appInsightsInstrumentationKey
    }
  }
}

// Named values referenced in XML policy
resource nvTokensPerMinute 'Microsoft.ApiManagement/service/namedValues@2024-05-01' = {
  parent: apim
  name: 'tokens-per-minute'
  properties: {
    displayName: 'tokens-per-minute'
    value: string(tokensPerMinute)
  }
}

resource nvTokenQuota 'Microsoft.ApiManagement/service/namedValues@2024-05-01' = {
  parent: apim
  name: 'token-quota'
  properties: {
    displayName: 'token-quota'
    value: string(tokenQuota)
  }
}

// Backend: Azure AI Content Safety (Managed Identity)
resource contentSafetyBackend 'Microsoft.ApiManagement/service/backends@2024-06-01-preview' = {
  parent: apim
  name: 'content-safety-backend'
  properties: {
    description: 'Azure AI Content Safety endpoint'
    url: endsWith(contentSafetyEndpoint, '/') ? substring(contentSafetyEndpoint, 0, length(contentSafetyEndpoint) - 1) : contentSafetyEndpoint
    protocol: 'http'
    credentials: {
      managedIdentity: {
        resource: 'https://cognitiveservices.azure.com'
      }
    }
  }
}

// Backend 1: Primary Azure OpenAI with Circuit Breaker
resource openAiPrimaryBackend 'Microsoft.ApiManagement/service/backends@2024-05-01' = {
  parent: apim
  name: 'aoai-backend-primary'
  properties: {
    description: 'Primary Azure OpenAI backend'
    url: endsWith(primaryOpenAiEndpoint, '/') ? '${primaryOpenAiEndpoint}openai' : '${primaryOpenAiEndpoint}/openai'
    protocol: 'http'
    circuitBreaker: {
      rules: [
        {
          name: 'PrimaryOpenAIBreaker'
          tripDuration: 'PT1M'
          acceptRetryAfter: true
          failureCondition: {
            count: 1
            interval: 'PT1M'
            statusCodeRanges: [
              {
                min: 429
                max: 429
              }
              {
                min: 500
                max: 599
              }
            ]
          }
        }
      ]
    }
  }
}

// Backend 2: Secondary (Failover) Azure OpenAI with Circuit Breaker
resource openAiSecondaryBackend 'Microsoft.ApiManagement/service/backends@2024-05-01' = {
  parent: apim
  name: 'aoai-backend-secondary'
  properties: {
    description: 'Secondary Azure OpenAI failover backend'
    url: endsWith(secondaryOpenAiEndpoint, '/') ? '${secondaryOpenAiEndpoint}openai' : '${secondaryOpenAiEndpoint}/openai'
    protocol: 'http'
    circuitBreaker: {
      rules: [
        {
          name: 'SecondaryOpenAIBreaker'
          tripDuration: 'PT1M'
          acceptRetryAfter: true
          failureCondition: {
            count: 1
            interval: 'PT1M'
            statusCodeRanges: [
              {
                min: 429
                max: 429
              }
              {
                min: 500
                max: 599
              }
            ]
          }
        }
      ]
    }
  }
}

// Backend Pool: Priority 1 (Primary) -> Priority 2 (Secondary)
resource openAiBackendPool 'Microsoft.ApiManagement/service/backends@2024-05-01' = {
  parent: apim
  name: 'aoai-backend-pool'
  properties: {
    description: 'Load-balanced Azure OpenAI backend pool with priority failover'
    type: 'Pool'
    pool: {
      services: [
        {
          id: openAiPrimaryBackend.id
          priority: 1
          weight: 100
        }
        {
          id: openAiSecondaryBackend.id
          priority: 2
          weight: 100
        }
      ]
    }
  }
}

// API: Azure OpenAI Gateway API (compatible with AzureOpenAI Python SDK)
resource openAiApi 'Microsoft.ApiManagement/service/apis@2024-05-01' = {
  parent: apim
  name: 'azure-openai-gateway'
  properties: {
    displayName: 'Azure OpenAI AI Gateway'
    description: 'Governed Azure OpenAI API with Content Safety, Token Limits, Load Balancing, and Token Metrics.'
    path: 'openai'
    protocols: [
      'https'
    ]
    subscriptionRequired: true
    subscriptionKeyParameterNames: {
      header: 'api-key'
      query: 'api-key'
    }
  }
}

// Operation: Chat Completions
resource chatCompletionsOp 'Microsoft.ApiManagement/service/apis/operations@2024-05-01' = {
  parent: openAiApi
  name: 'chat-completions'
  properties: {
    displayName: 'Chat Completions'
    method: 'POST'
    urlTemplate: '/deployments/{deployment-id}/chat/completions'
    templateParameters: [
      {
        name: 'deployment-id'
        type: 'string'
        required: true
      }
    ]
  }
}

// Operation: Embeddings
resource embeddingsOp 'Microsoft.ApiManagement/service/apis/operations@2024-05-01' = {
  parent: openAiApi
  name: 'embeddings'
  properties: {
    displayName: 'Embeddings'
    method: 'POST'
    urlTemplate: '/deployments/{deployment-id}/embeddings'
    templateParameters: [
      {
        name: 'deployment-id'
        type: 'string'
        required: true
      }
    ]
  }
}

// API Policy
resource openAiApiPolicy 'Microsoft.ApiManagement/service/apis/policies@2024-05-01' = {
  parent: openAiApi
  name: 'policy'
  dependsOn: [
    nvTokensPerMinute
    nvTokenQuota
    contentSafetyBackend
    openAiBackendPool
  ]
  properties: {
    format: 'rawxml'
    value: loadTextContent('../policies/openai-gateway-policy.xml')
  }
}

// API Diagnostics -> Application Insights
resource openAiApiDiagnostics 'Microsoft.ApiManagement/service/apis/diagnostics@2024-05-01' = {
  parent: openAiApi
  name: 'applicationinsights'
  properties: {
    loggerId: appInsightsLogger.id
    alwaysLog: 'allErrors'
    httpCorrelationProtocol: 'W3C'
    logClientIp: true
    sampling: {
      samplingType: 'fixed'
      percentage: 100
    }
  }
}

// Demo Subscription scoped to the Azure OpenAI Gateway API
resource pocSubscription 'Microsoft.ApiManagement/service/subscriptions@2024-05-01' = {
  parent: apim
  name: 'ai-gateway-poc-sub'
  properties: {
    displayName: 'AI Gateway PoC Subscription'
    scope: '/apis/${openAiApi.name}'
    state: 'active'
    allowTracing: true
  }
}

output id string = apim.id
output name string = apim.name
output gatewayUrl string = apim.properties.gatewayUrl
output principalId string = apim.identity.principalId
