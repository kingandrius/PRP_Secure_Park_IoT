// =====================================================================
// PRP Secure Park IoT - Azure base (step 1)
// Deploys at SUBSCRIPTION level so one command can (re)build everything:
//   1. the PRP resource group (separate from the Proftask resources)
//   2. everything inside it (see iot.bicep)
// =====================================================================
targetScope = 'subscription'

@description('EU region for all PRP resources (GDPR: data stays in the EU).')
param location string = 'northeurope'

@description('Resource group for the PRP only, so policies and the restore test never touch Proftask resources.')
param resourceGroupName string = 'rg-prp-secure-park'

@description('IoT Hub name. Must be unique across all of Azure, e.g. fonteyn-prp-iot-as01.')
param iotHubName string

@description('Object ID of the admin who manages devices. Get it with: az ad signed-in-user show --query id -o tsv')
param adminObjectId string

// Tags on every resource: who owns it, what it is for, what kind of data it holds.
// Used for cost reporting (LO4) and enforced by Azure Policy (see iot.bicep).
var tags = {
  project: 'PRP-SecurePark'
  owner: 'Andrius Savickis'
  environment: 'poc'
  dataClassification: 'personal-data'
}

resource rg 'Microsoft.Resources/resourceGroups@2024-03-01' = {
  name: resourceGroupName
  location: location
  tags: tags
}

module iot 'iot.bicep' = {
  name: 'prp-iot-base'
  scope: rg
  params: {
    location: location
    iotHubName: iotHubName
    adminObjectId: adminObjectId
    tags: tags
  }
}

output resourceGroup string = rg.name
output iotHubHostName string = iot.outputs.iotHubHostName
output logAnalyticsWorkspace string = iot.outputs.logAnalyticsName
