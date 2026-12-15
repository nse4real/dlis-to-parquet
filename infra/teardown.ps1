param(
    [string]$ResourceGroup = "rg-dlis-to-parquet-uk"
)

Write-Host "Deleting resource group $ResourceGroup..." -ForegroundColor Yellow
az group delete -n $ResourceGroup --yes --no-wait
Write-Host "Teardown initiated for $ResourceGroup." -ForegroundColor Green
