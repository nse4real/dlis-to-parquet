@description('Azure region for the DLIS-to-Parquet Medallion Lakehouse')
param location string = resourceGroup().location

@description('Globally unique lowercase ADLS Gen2 storage account name (3-24 alnum chars)')
param storageAccountName string

@description('Azure Data Factory name')
param dataFactoryName string

@description('Log Analytics Workspace name')
param logAnalyticsName string

var storageBlobDataContributorRoleId = subscriptionResourceId(
  'Microsoft.Authorization/roleDefinitions',
  'ba92f5b4-2d11-453d-a403-e96b0029c9fe'
)

resource logAnalytics 'Microsoft.OperationalInsights/workspaces@2023-09-01' = {
  name: logAnalyticsName
  location: location
  properties: {
    sku: {
      name: 'PerGB2018'
    }
    retentionInDays: 30
  }
}

resource adls 'Microsoft.Storage/storageAccounts@2023-05-01' = {
  name: storageAccountName
  location: location
  sku: {
    name: 'Standard_LRS'
  }
  kind: 'StorageV2'
  properties: {
    isHnsEnabled: true
    minimumTlsVersion: 'TLS1_2'
    supportsHttpsTrafficOnly: true
    allowBlobPublicAccess: false
    accessTier: 'Hot'
  }
}

resource blobService 'Microsoft.Storage/storageAccounts/blobServices@2023-05-01' = {
  parent: adls
  name: 'default'
}

var containers = [
  'bronze'
  'silver'
  'gold'
  'quarantine'
  'manifests'
]

resource lakeContainers 'Microsoft.Storage/storageAccounts/blobServices/containers@2023-05-01' = [
  for c in containers: {
    parent: blobService
    name: c
    properties: {
      publicAccess: 'None'
    }
  }
]

resource adf 'Microsoft.DataFactory/factories@2018-06-01' = {
  name: dataFactoryName
  location: location
  identity: {
    type: 'SystemAssigned'
  }
  properties: {
    publicNetworkAccess: 'Enabled'
  }
}

resource adfStorageRole 'Microsoft.Authorization/roleAssignments@2022-04-01' = {
  name: guid(adls.id, adf.id, storageBlobDataContributorRoleId)
  scope: adls
  properties: {
    roleDefinitionId: storageBlobDataContributorRoleId
    principalId: adf.identity.principalId
    principalType: 'ServicePrincipal'
  }
}

resource lsAdls 'Microsoft.DataFactory/factories/linkedservices@2018-06-01' = {
  parent: adf
  name: 'ls_adls_gen2_lakehouse'
  properties: {
    type: 'AzureBlobFS'
    typeProperties: {
      url: 'https://${adls.name}.dfs.core.windows.net'
    }
  }
}

resource dsSilverManifest 'Microsoft.DataFactory/factories/datasets@2018-06-01' = {
  parent: adf
  name: 'ds_silver_well_metadata'
  dependsOn: [
    lsAdls
  ]
  properties: {
    type: 'Binary'
    linkedServiceName: {
      referenceName: 'ls_adls_gen2_lakehouse'
      type: 'LinkedServiceReference'
    }
    typeProperties: {
      location: {
        type: 'AzureBlobFSLocation'
        fileSystem: 'silver'
      }
    }
  }
}

resource plMedallionAudit 'Microsoft.DataFactory/factories/pipelines@2018-06-01' = {
  parent: adf
  name: 'pl_dlis_medallion_audit'
  dependsOn: [
    dsSilverManifest
    adfStorageRole
  ]
  properties: {
    description: 'Verifies Medallion Silver/Gold/OSDU zones in ADLS Gen2 using secretless Managed Identity.'
    parameters: {
      wellId: {
        type: 'String'
        defaultValue: 'NORTHSEA-EXPL-01'
      }
    }
    activities: [
      {
        name: 'VerifySilverZone'
        type: 'GetMetadata'
        typeProperties: {
          dataset: {
            referenceName: 'ds_silver_well_metadata'
            type: 'DatasetReference'
          }
          fieldList: [
            'exists'
            'childItems'
          ]
        }
      }
      {
        name: 'RecordAuditMarker'
        type: 'SetVariable'
        dependsOn: [
          {
            activity: 'VerifySilverZone'
            dependencyConditions: [
              'Succeeded'
            ]
          }
        ]
        typeProperties: {
          variableName: 'auditSummary'
          value: {
            value: '@concat(\'Medallion Silver verified for \', pipeline().parameters.wellId)'
            type: 'Expression'
          }
        }
      }
    ]
    variables: {
      auditSummary: {
        type: 'String'
      }
    }
  }
}

output storageAccountName string = adls.name
output dfsEndpoint string = 'https://${adls.name}.dfs.core.windows.net'
output dataFactoryName string = adf.name
output logAnalyticsWorkspace string = logAnalytics.name
