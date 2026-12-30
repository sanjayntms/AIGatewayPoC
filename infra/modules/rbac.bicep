param apimPrincipalId string
param primaryFoundryName string
param secondaryOpenAiName string

// Cognitive Services OpenAI User: 5e0bd9bd-7b93-4f28-af87-19fc36ad61bd
var openAiUserRoleId = subscriptionResourceId('Microsoft.Authorization/roleDefinitions', '5e0bd9bd-7b93-4f28-af87-19fc36ad61bd')

// Cognitive Services User: a97b65f3-24c7-4388-baec-2e87135dc908
var cognitiveServicesUserRoleId = subscriptionResourceId('Microsoft.Authorization/roleDefinitions', 'a97b65f3-24c7-4388-baec-2e87135dc908')

resource primaryFoundry 'Microsoft.CognitiveServices/accounts@2024-10-01' existing = {
  name: primaryFoundryName
}

resource secondaryOpenAi 'Microsoft.CognitiveServices/accounts@2024-10-01' existing = {
  name: secondaryOpenAiName
}

resource primaryFoundryOpenAiRole 'Microsoft.Authorization/roleAssignments@2022-04-01' = {
  name: guid(primaryFoundry.id, apimPrincipalId, openAiUserRoleId)
  scope: primaryFoundry
  properties: {
    roleDefinitionId: openAiUserRoleId
    principalId: apimPrincipalId
    principalType: 'ServicePrincipal'
  }
}

resource primaryFoundryCognitiveUserRole 'Microsoft.Authorization/roleAssignments@2022-04-01' = {
  name: guid(primaryFoundry.id, apimPrincipalId, cognitiveServicesUserRoleId)
  scope: primaryFoundry
  properties: {
    roleDefinitionId: cognitiveServicesUserRoleId
    principalId: apimPrincipalId
    principalType: 'ServicePrincipal'
  }
}

resource secondaryOpenAiRole 'Microsoft.Authorization/roleAssignments@2022-04-01' = {
  name: guid(secondaryOpenAi.id, apimPrincipalId, openAiUserRoleId)
  scope: secondaryOpenAi
  properties: {
    roleDefinitionId: openAiUserRoleId
    principalId: apimPrincipalId
    principalType: 'ServicePrincipal'
  }
}
