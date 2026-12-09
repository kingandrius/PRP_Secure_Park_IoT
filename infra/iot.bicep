// =====================================================================
// PRP Secure Park IoT - resources inside the PRP resource group
// Post office analogy:
//   IoT Hub        = the post office Microsoft runs for us
//   Log Analytics  = the logbook of everyone who came to the counter
//   Role assignment= the staff badge: who may register or block devices
//   Azure Policy   = the house rules for the whole building
// =====================================================================
param location string
param iotHubName string
param adminObjectId string
param tags object

@description('Regions that Azure Policy allows in this resource group (EU only, GDPR).')
param allowedLocations array = [
  'northeurope'
  'westeurope'
]

// ---------------------------------------------------------------------
// 1. Logbook: Log Analytics workspace, logs kept 30 days (GDPR: storage limitation)
// ---------------------------------------------------------------------
resource logs 'Microsoft.OperationalInsights/workspaces@2023-09-01' = {
  name: 'log-${iotHubName}'
  location: location
  tags: tags
  properties: {
    sku: {
      name: 'PerGB2018'
    }
    retentionInDays: 30
  }
}

// ---------------------------------------------------------------------
// 2. Post office: IoT Hub, Free tier (F1)
// ---------------------------------------------------------------------
resource iotHub 'Microsoft.Devices/IotHubs@2023-06-30' = {
  name: iotHubName
  location: location
  tags: tags
  sku: {
    name: 'F1'
    capacity: 1
  }
  properties: {
    // Zero Trust: no shared keys for people or apps. Managing the hub
    // only works through Microsoft Entra ID (with MFA) + RBAC.
    disableLocalAuth: true
    // Devices may ONLY sign in with an X.509 certificate (their passport),
    // never with a password-like SAS key.
    disableDeviceSAS: true
    disableModuleSAS: true
    eventHubEndpoints: {
      events: {
        // Messages wait at most 1 day in the hub (GDPR: keep data no longer than needed).
        retentionTimeInDays: 1
        // The Free tier always uses 2 partitions.
        partitionCount: 2
      }
    }
  }
}

// ---------------------------------------------------------------------
// 3. Send the hub's connection logs (accepted AND refused devices) to the logbook
// ---------------------------------------------------------------------
resource hubDiagnostics 'Microsoft.Insights/diagnosticSettings@2021-05-01-preview' = {
  name: 'send-to-log-analytics'
  scope: iotHub
  properties: {
    workspaceId: logs.id
    logs: [
      {
        category: 'Connections'
        enabled: true
      }
    ]
    metrics: [
      {
        category: 'AllMetrics'
        enabled: true
      }
    ]
  }
}

// ---------------------------------------------------------------------
// 4. Staff badges: least privilege, on THIS hub only.
//    - IoT Hub Registry Contributor: add, disable and delete devices
//      (Microsoft.Devices/IotHubs/devices/*)
//    - IoT Hub Data Reader: read-only, needed to LIST devices, because
//      listing is a query that requires Microsoft.Devices/IotHubs/twins/read
//    The admin can never send messages as a device or change the hub itself.
// ---------------------------------------------------------------------
var adminRoleIds = [
  '4ea46cd5-c1b2-4a8e-910b-273211f9ce47' // IoT Hub Registry Contributor
  'b447c946-2db7-41ec-983d-d8bf3b1c77e3' // IoT Hub Data Reader
]

resource adminRoles 'Microsoft.Authorization/roleAssignments@2022-04-01' = [for roleId in adminRoleIds: {
  name: guid(iotHub.id, adminObjectId, roleId)
  scope: iotHub
  properties: {
    roleDefinitionId: subscriptionResourceId('Microsoft.Authorization/roleDefinitions', roleId)
    principalId: adminObjectId
    principalType: 'User'
  }
}]

// ---------------------------------------------------------------------
// 5. House rules (Azure Policy, only on this resource group)
//    a) resources may only be created in EU regions
//    b) every resource must carry the governance tags
// ---------------------------------------------------------------------
resource allowedLocationsPolicy 'Microsoft.Authorization/policyAssignments@2022-06-01' = {
  name: 'prp-allowed-locations-eu'
  properties: {
    displayName: 'PRP: only EU regions (GDPR)'
    policyDefinitionId: tenantResourceId('Microsoft.Authorization/policyDefinitions', 'e56962a6-4747-49cd-b67b-bf8b01975c4c')
    parameters: {
      listOfAllowedLocations: {
        value: allowedLocations
      }
    }
  }
}

var requiredTags = [
  'project'
  'owner'
  'dataClassification'
]

resource requireTagPolicies 'Microsoft.Authorization/policyAssignments@2022-06-01' = [for tagName in requiredTags: {
  name: 'prp-require-tag-${tagName}'
  properties: {
    displayName: 'PRP: require tag "${tagName}" on resources'
    policyDefinitionId: tenantResourceId('Microsoft.Authorization/policyDefinitions', '871b6d14-10aa-478d-b590-94f262ecfa99')
    parameters: {
      tagName: {
        value: tagName
      }
    }
  }
}]

output iotHubHostName string = iotHub.properties.hostName
output logAnalyticsName string = logs.name
