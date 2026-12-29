#requires -Version 7.4
using namespace System.Security.Cryptography

[CmdletBinding(DefaultParameterSetName='Publish')]
param(
    [Parameter(Mandatory, ParameterSetName='Setup')][switch]$Register,
    [Parameter(Mandatory, ParameterSetName='Publish')][string]$Post
)
$ErrorActionPreference = 'Stop'
$PSNativeCommandUseErrorActionPreference = $true
$directory = Join-Path $HOME '.samuelcox-blog'
$provider = [CngProvider]::MicrosoftPlatformCryptoProvider
$keyName = 'samuelcox-blog-publisher'
if ($Register -and ![CngKey]::Exists($keyName, $provider)) {
    $parameters = [CngKeyCreationParameters]::new()
    $parameters.Provider = $provider
    $parameters.ExportPolicy = [CngExportPolicies]::None
    $parameters.KeyUsage = [CngKeyUsages]::Signing
    $parameters.Parameters.Add([CngProperty]::new('Length', [BitConverter]::GetBytes(2048), 0))
    [CngKey]::Create([CngAlgorithm]::Rsa, $keyName, $parameters).Dispose()
}
$key = [CngKey]::Open($keyName, $provider)
$rsa = [RSACng]::new($key)
try {
    if ($Register) {
        $rsa.ExportSubjectPublicKeyInfoPem() | gh secret set BLOG_AUTHOR_PUBLIC_KEY --env production
        Get-Content -Raw (Join-Path $directory 'runtime.json') | gh secret set BLOG_TLS --env production
        return
    }

    function ConvertTo-JwtPart([byte[]]$Bytes) {
        return [Convert]::ToBase64String($Bytes).TrimEnd('=').Replace('+', '-').Replace('/', '_')
    }
    $now = [DateTimeOffset]::UtcNow.ToUnixTimeSeconds()
    $claims = @{
        iss = 'urn:samuelcox:author'
        aud = 'urn:samuelcox:blog:publisher'
        permission = 'blog-write'
        iat = $now
        exp = $now + 60
        jti = [guid]::NewGuid().ToString()
    } | ConvertTo-Json -Compress
    $header = ConvertTo-JwtPart ([Text.Encoding]::UTF8.GetBytes('{"alg":"RS256","typ":"JWT"}'))
    $payload = ConvertTo-JwtPart ([Text.Encoding]::UTF8.GetBytes($claims))
    $signature = $rsa.SignData([Text.Encoding]::ASCII.GetBytes("$header.$payload"),
        [HashAlgorithmName]::SHA256, [RSASignaturePadding]::Pkcs1)
    "$header.$payload.$(ConvertTo-JwtPart $signature)" | python "$PSScriptRoot/blog-post.py" $Post
} finally {
    $rsa.Dispose()
    $key.Dispose()
}
