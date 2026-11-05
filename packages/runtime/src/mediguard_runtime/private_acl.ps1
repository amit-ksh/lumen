param(
    [Parameter(Mandatory=$true)][string]$LiteralPath,
    [Parameter(Mandatory=$true)][ValidateSet('VerifyDirectory','VerifyFile')][string]$Action
)
$ErrorActionPreference='Stop'
Set-StrictMode -Version Latest
$stage='inspect'
try {
    # Resolve built-in modules from this host, not an inherited cross-version PSModulePath.
    Import-Module -Name "$PSHOME\Modules\Microsoft.PowerShell.Management\Microsoft.PowerShell.Management.psd1" -ErrorAction Stop
    Import-Module -Name "$PSHOME\Modules\Microsoft.PowerShell.Security\Microsoft.PowerShell.Security.psd1" -ErrorAction Stop
    $item=Get-Item -LiteralPath $LiteralPath -Force
    if (($item.Attributes -band [IO.FileAttributes]::ReparsePoint) -ne 0) { throw 'reparse' }
    $directory=$Action -ne 'VerifyFile'
    if ($item.PSIsContainer -ne $directory) { throw 'kind' }
    $sid=[Security.Principal.WindowsIdentity]::GetCurrent().User
    $acl=Get-Acl -LiteralPath $LiteralPath
    if ($acl.GetOwner([Security.Principal.SecurityIdentifier]).Value -ne $sid.Value) { throw 'owner' }
    $stage='verify'
    if ($directory -and -not $acl.AreAccessRulesProtected) { throw 'inheritance' }
    $rules=@($acl.GetAccessRules($true,$true,[Security.Principal.SecurityIdentifier]))
    if ($rules.Count -eq 0) { throw 'rules' }
    $ownerAccess=$false
    foreach ($rule in $rules) {
        $principal=$rule.IdentityReference.Value
        # Python 3.13 mkdir(0700) includes OWNER RIGHTS, SYSTEM and Administrators.
        # These privileged principals are explicitly outside ordinary-user protection.
        if ($principal -ne $sid.Value -and $principal -notin @('S-1-3-4','S-1-5-18','S-1-5-32-544')) { throw 'principal' }
        if ($rule.AccessControlType -ne [Security.AccessControl.AccessControlType]::Allow -or $rule.FileSystemRights -ne [Security.AccessControl.FileSystemRights]::FullControl) { throw 'rights' }
        if ($principal -eq $sid.Value -or $principal -eq 'S-1-3-4') { $ownerAccess=$true }
    }
    if (-not $ownerAccess) { throw 'owner-access' }
    Write-Output 'private_acl: pass'
    exit 0
} catch {
    Write-Output ('private_acl: fail ' + $stage + ' ' + $_.Exception.GetType().Name)
    exit 1
}
