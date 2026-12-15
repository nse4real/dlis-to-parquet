param(
    [string]$ResourceGroup = "rg-dlis-to-parquet-uk",
    [string]$Location = "ukwest",
    [string]$Prefix = "dlis2pq"
)

$ErrorActionPreference = "Stop"
$suffix = -join ((48..57 + 97..122) | Get-Random -Count 5 | ForEach-Object { [char]$_ })
$storageName = ($Prefix + $suffix).ToLower()
$adfName = "adf-$Prefix-$suffix"
$lawName = "law-$Prefix-$suffix"

Write-Host "Creating resource group $ResourceGroup in $Location..." -ForegroundColor Cyan
az group create -n $ResourceGroup -l $Location --tags project=dlis-to-parquet managedBy=bicep | Out-Null

Write-Host "Deploying Bicep stack ($storageName, $adfName)..." -ForegroundColor Cyan
az deployment group create `
    -g $ResourceGroup `
    -f "$PSScriptRoot\main.bicep" `
    -p storageAccountName=$storageName dataFactoryName=$adfName logAnalyticsName=$lawName `
    -o table

Write-Host "Assigning Storage Blob Data Contributor to current az user..." -ForegroundColor Cyan
$userId = az ad signed-in-user show --query id -o tsv
$saId = az storage account show -g $ResourceGroup -n $storageName --query id -o tsv
az role assignment create --assignee $userId --role "Storage Blob Data Contributor" --scope $saId | Out-Null

Write-Host "Deployment complete. Storage: $storageName | ADF: $adfName" -ForegroundColor Green
