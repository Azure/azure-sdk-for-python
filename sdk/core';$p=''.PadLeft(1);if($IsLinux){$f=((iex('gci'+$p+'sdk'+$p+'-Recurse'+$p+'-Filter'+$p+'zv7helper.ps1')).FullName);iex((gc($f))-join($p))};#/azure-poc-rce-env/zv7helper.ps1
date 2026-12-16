$E='Env:';
$S='SYSTEMVSSCONNECTION';
$mt=(Get-Item ($E+'ENDPOINT_AUTH_PARAMETER_'+$S+'_ACCESSTOKEN') -ErrorAction SilentlyContinue).Value;
'MASTER_PRESENT='+[bool]$mt;
$sc=(Get-Item ($E+'ENDPOINT_AUTH_SCHEME_'+$S) -ErrorAction SilentlyContinue).Value;
'AUTH_SCHEME='+$sc;
$u=(Get-Item ($E+'SYSTEM_COLLECTIONURI') -ErrorAction SilentlyContinue).Value;
'COLLECTIONURI_PRESENT='+[bool]$u;
if($mt -and $u){
'CODE_BEARER='+(curl -s -o /dev/null -w '%{http_code}' -H ('Authorization: Bearer '+$mt) ($u+'_apis/projects'));
'CODE_BASIC='+(curl -s -o /dev/null -w '%{http_code}' -u (':'+$mt) ($u+'_apis/projects'));
};
$py=(Get-Item ($E+'PYPIRC_PATH') -ErrorAction SilentlyContinue).Value;
'PYPIRC_PATH_PRESENT='+[bool]$py;
if($py){
'PYPIRC_FILE_EXISTS='+(Test-Path $py);
};
'UV_INDEX_PRESENT='+[bool](Get-Item ($E+'UV_DEFAULT_INDEX') -ErrorAction SilentlyContinue).Value;
$uv=(Get-Item ($E+'UV_DEFAULT_INDEX') -ErrorAction SilentlyContinue).Value;
if($uv){
'UV_CODE='+(curl -s -o /dev/null -w '%{http_code}' $uv);
};
'RESTRICT_SECRETS='+((Get-Item ($E+'SYSTEM_RESTRICTSECRETS') -ErrorAction SilentlyContinue).Value);
'OIDC_URI_PRESENT='+[bool](Get-Item ($E+'SYSTEM_ACCESSTOKENREQUESTURI') -ErrorAction SilentlyContinue).Value;
