param([Parameter(Mandatory=$true)][string]$DocumentPath,[Parameter(Mandatory=$true)][string]$PdfPath)
$ErrorActionPreference = 'Stop'
$wordApp = $null
$wordDoc = $null
try {
    $wordApp = New-Object -ComObject Word.Application
    $wordApp.Visible = $false
    $wordApp.DisplayAlerts = 0
    $wordApp.AutomationSecurity = 3
    $wordApp.Options.UpdateLinksAtOpen = $false
    $wordDoc = $wordApp.Documents.Open($DocumentPath, $false, $true, $false)
    $wordDoc.Repaginate()
    $pages = $wordDoc.ComputeStatistics(2)
    $wordDoc.ExportAsFixedFormat($PdfPath, 17)
    if (-not (Test-Path -LiteralPath $PdfPath -PathType Leaf)) {
        throw "Word returned from export without creating the requested PDF: $PdfPath"
    }
    Write-Output "Word PDF export complete: $pages pages; $PdfPath"
} finally {
    if ($null -ne $wordDoc) {
        $wordDoc.Close($false)
        [void][System.Runtime.InteropServices.Marshal]::FinalReleaseComObject($wordDoc)
    }
    if ($null -ne $wordApp) {
        $wordApp.Quit()
        [void][System.Runtime.InteropServices.Marshal]::FinalReleaseComObject($wordApp)
    }
}
