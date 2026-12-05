```py
namespace azure.security.attestation

    class azure.security.attestation.AttestationServiceClient: implements ContextManager 
        attestation: AttestationOperations
        metadata_configuration: MetadataConfigurationOperations
        policy: PolicyOperations
        policy_certificates: PolicyCertificatesOperations
        signing_certificates: SigningCertificatesOperations
        tcb_baselines: TcbBaselinesOperations

        def __init__(
                self, 
                endpoint: str, 
                credential: TokenCredential, 
                *, 
                api_version: str = ..., 
                **kwargs: Any
            ) -> None: ...

        def close(self) -> None: ...

        def send_request(
                self, 
                request: HttpRequest, 
                *, 
                stream: bool = False, 
                **kwargs: Any
            ) -> HttpResponse: ...


namespace azure.security.attestation.aio

    class azure.security.attestation.aio.AttestationServiceClient: implements AsyncContextManager 
        attestation: AttestationOperations
        metadata_configuration: MetadataConfigurationOperations
        policy: PolicyOperations
        policy_certificates: PolicyCertificatesOperations
        signing_certificates: SigningCertificatesOperations
        tcb_baselines: TcbBaselinesOperations

        def __init__(
                self, 
                endpoint: str, 
                credential: AsyncTokenCredential, 
                *, 
                api_version: str = ..., 
                **kwargs: Any
            ) -> None: ...

        async def close(self) -> None: ...

        def send_request(
                self, 
                request: HttpRequest, 
                *, 
                stream: bool = False, 
                **kwargs: Any
            ) -> Awaitable[AsyncHttpResponse]: ...


namespace azure.security.attestation.aio.operations

    class azure.security.attestation.aio.operations.AttestationOperations:

        def __init__(
                self, 
                *args, 
                **kwargs
            ) -> None: ...

        @overload
        async def attest_azure_guest(
                self, 
                *, 
                attestation_info: Optional[str] = ..., 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> SealedAttestationResponse: ...

        @overload
        async def attest_azure_guest(
                self, 
                body: AttestAzureGuestRequest, 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> SealedAttestationResponse: ...

        @overload
        async def attest_azure_guest(
                self, 
                body: IO[bytes], 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> SealedAttestationResponse: ...

        @overload
        async def attest_open_enclave(
                self, 
                *, 
                content_type: str = "application/json", 
                draft_policy_for_attestation: Optional[str] = ..., 
                init_time_data: Optional[InitTimeData] = ..., 
                nonce: Optional[str] = ..., 
                report: Optional[bytes] = ..., 
                runtime_data: Optional[RuntimeData] = ..., 
                **kwargs: Any
            ) -> AttestationResponse: ...

        @overload
        async def attest_open_enclave(
                self, 
                body: AttestOpenEnclaveRequest1, 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> AttestationResponse: ...

        @overload
        async def attest_open_enclave(
                self, 
                body: IO[bytes], 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> AttestationResponse: ...

        @overload
        async def attest_sev_snp_vm(
                self, 
                *, 
                content_type: str = "application/json", 
                draft_policy_for_attestation: Optional[str] = ..., 
                init_time_data: Optional[InitTimeData] = ..., 
                nonce: Optional[str] = ..., 
                report: Optional[str] = ..., 
                runtime_data: Optional[RuntimeData] = ..., 
                **kwargs: Any
            ) -> AttestationResponse: ...

        @overload
        async def attest_sev_snp_vm(
                self, 
                body: AttestSevSnpVmRequest, 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> AttestationResponse: ...

        @overload
        async def attest_sev_snp_vm(
                self, 
                body: IO[bytes], 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> AttestationResponse: ...

        @overload
        async def attest_sgx_enclave(
                self, 
                *, 
                content_type: str = "application/json", 
                draft_policy_for_attestation: Optional[str] = ..., 
                init_time_data: Optional[InitTimeData] = ..., 
                nonce: Optional[str] = ..., 
                quote: Optional[bytes] = ..., 
                runtime_data: Optional[RuntimeData] = ..., 
                **kwargs: Any
            ) -> AttestationResponse: ...

        @overload
        async def attest_sgx_enclave(
                self, 
                body: AttestSgxEnclaveRequest1, 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> AttestationResponse: ...

        @overload
        async def attest_sgx_enclave(
                self, 
                body: IO[bytes], 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> AttestationResponse: ...

        @overload
        async def attest_tdx_vm(
                self, 
                *, 
                content_type: str = "application/json", 
                init_time_data: Optional[InitTimeData] = ..., 
                nonce: Optional[str] = ..., 
                quote: Optional[bytes] = ..., 
                runtime_data: Optional[RuntimeData] = ..., 
                **kwargs: Any
            ) -> AttestationResponse: ...

        @overload
        async def attest_tdx_vm(
                self, 
                body: AttestTdxVmRequest, 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> AttestationResponse: ...

        @overload
        async def attest_tdx_vm(
                self, 
                body: IO[bytes], 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> AttestationResponse: ...

        @overload
        async def attest_tpm(
                self, 
                *, 
                content_type: str = "application/json", 
                data: Optional[bytes] = ..., 
                **kwargs: Any
            ) -> TpmAttestationResponse: ...

        @overload
        async def attest_tpm(
                self, 
                body: AttestTpmRequest, 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> TpmAttestationResponse: ...

        @overload
        async def attest_tpm(
                self, 
                body: IO[bytes], 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> TpmAttestationResponse: ...


    class azure.security.attestation.aio.operations.MetadataConfigurationOperations:

        def __init__(
                self, 
                *args, 
                **kwargs
            ) -> None: ...

        @distributed_trace_async
        async def get(self, **kwargs: Any) -> OpenIDConfigurationResponse: ...


    class azure.security.attestation.aio.operations.PolicyCertificatesOperations:

        def __init__(
                self, 
                *args, 
                **kwargs
            ) -> None: ...

        @overload
        async def add(
                self, 
                *, 
                content_type: str = "application/json", 
                policy_certificate_to_add: str, 
                **kwargs: Any
            ) -> PolicyCertificatesModifyResponse: ...

        @overload
        async def add(
                self, 
                body: AddRequest, 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> PolicyCertificatesModifyResponse: ...

        @overload
        async def add(
                self, 
                body: IO[bytes], 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> PolicyCertificatesModifyResponse: ...

        @distributed_trace_async
        async def get(self, **kwargs: Any) -> PolicyCertificatesResponse: ...

        @overload
        async def remove(
                self, 
                *, 
                content_type: str = "application/json", 
                policy_certificate_to_remove: str, 
                **kwargs: Any
            ) -> PolicyCertificatesModifyResponse: ...

        @overload
        async def remove(
                self, 
                body: RemoveRequest, 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> PolicyCertificatesModifyResponse: ...

        @overload
        async def remove(
                self, 
                body: IO[bytes], 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> PolicyCertificatesModifyResponse: ...


    class azure.security.attestation.aio.operations.PolicyOperations:

        def __init__(
                self, 
                *args, 
                **kwargs
            ) -> None: ...

        @distributed_trace_async
        async def get(
                self, 
                attestation_type: Union[str, AttestationType], 
                **kwargs: Any
            ) -> PolicyResponse: ...

        @distributed_trace_async
        async def reset(
                self, 
                attestation_type: Union[str, AttestationType], 
                policy_jws: str, 
                **kwargs: Any
            ) -> PolicyResponse: ...

        @distributed_trace_async
        async def set(
                self, 
                attestation_type: Union[str, AttestationType], 
                new_attestation_policy: str, 
                **kwargs: Any
            ) -> PolicyResponse: ...


    class azure.security.attestation.aio.operations.SigningCertificatesOperations:

        def __init__(
                self, 
                *args, 
                **kwargs
            ) -> None: ...

        @distributed_trace_async
        async def get(self, **kwargs: Any) -> JsonWebKeySet: ...


    class azure.security.attestation.aio.operations.TcbBaselinesOperations:

        def __init__(
                self, 
                *args, 
                **kwargs
            ) -> None: ...

        @distributed_trace_async
        @api_version_validation(params_added_on={'2027-01-01-preview': ['baseline_version']}, api_versions_list=['2025-06-01', '2027-01-01-preview'])
        async def get(
                self, 
                attestation_type: Union[str, AttestationType], 
                *, 
                baseline_version: Optional[str] = ..., 
                **kwargs: Any
            ) -> TcbBaselineResult: ...


namespace azure.security.attestation.models

    class azure.security.attestation.models.AttestOpenEnclaveRequest(_Model):
        draft_policy_for_attestation: Optional[str]
        init_time_data: Optional[InitTimeData]
        nonce: Optional[str]
        report: Optional[bytes]
        runtime_data: Optional[RuntimeData]

        @overload
        def __init__(
                self, 
                *, 
                draft_policy_for_attestation: Optional[str] = ..., 
                init_time_data: Optional[InitTimeData] = ..., 
                nonce: Optional[str] = ..., 
                report: Optional[bytes] = ..., 
                runtime_data: Optional[RuntimeData] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.security.attestation.models.AttestSgxEnclaveRequest(_Model):
        draft_policy_for_attestation: Optional[str]
        init_time_data: Optional[InitTimeData]
        nonce: Optional[str]
        quote: Optional[bytes]
        runtime_data: Optional[RuntimeData]

        @overload
        def __init__(
                self, 
                *, 
                draft_policy_for_attestation: Optional[str] = ..., 
                init_time_data: Optional[InitTimeData] = ..., 
                nonce: Optional[str] = ..., 
                quote: Optional[bytes] = ..., 
                runtime_data: Optional[RuntimeData] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.security.attestation.models.AttestationCertificateManagementBody(_Model):
        policy_certificate: Optional[JsonWebKey]

        @overload
        def __init__(
                self, 
                *, 
                policy_certificate: Optional[JsonWebKey] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.security.attestation.models.AttestationResponse(_Model):
        token: Optional[str]

        @overload
        def __init__(
                self, 
                *, 
                token: Optional[str] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.security.attestation.models.AttestationResult(_Model):
        cnf: Optional[dict[str, str]]
        deprecated_enclave_held_data: Optional[bytes]
        deprecated_enclave_held_data2: Optional[bytes]
        deprecated_is_debuggable: Optional[bool]
        deprecated_mr_enclave: Optional[str]
        deprecated_mr_signer: Optional[str]
        deprecated_policy_hash: Optional[bytes]
        deprecated_policy_signer: Optional[JsonWebKey]
        deprecated_product_id: Optional[float]
        deprecated_rp_data: Optional[str]
        deprecated_sgx_collateral: Optional[dict[str, str]]
        deprecated_tee: Optional[str]
        deprecated_version: Optional[str]
        enclave_held_data: Optional[bytes]
        exp: Optional[datetime]
        iat: Optional[datetime]
        inittime_claims: Optional[dict[str, str]]
        is_debuggable: Optional[bool]
        iss: Optional[str]
        jti: Optional[str]
        mr_enclave: Optional[str]
        mr_signer: Optional[str]
        nbf: Optional[datetime]
        nonce: Optional[str]
        policy_claims: Optional[dict[str, str]]
        policy_hash: Optional[bytes]
        policy_signer: Optional[JsonWebKey]
        product_id: Optional[float]
        runtime_claims: Optional[dict[str, str]]
        sgx_collateral: Optional[dict[str, str]]
        svn: Optional[float]
        verifier_type: Optional[str]
        version: Optional[str]
        x_ms_sgx_svn: Optional[float]

        @overload
        def __init__(
                self, 
                *, 
                cnf: Optional[dict[str, str]] = ..., 
                deprecated_enclave_held_data: Optional[bytes] = ..., 
                deprecated_enclave_held_data2: Optional[bytes] = ..., 
                deprecated_is_debuggable: Optional[bool] = ..., 
                deprecated_mr_enclave: Optional[str] = ..., 
                deprecated_mr_signer: Optional[str] = ..., 
                deprecated_policy_hash: Optional[bytes] = ..., 
                deprecated_policy_signer: Optional[JsonWebKey] = ..., 
                deprecated_product_id: Optional[float] = ..., 
                deprecated_rp_data: Optional[str] = ..., 
                deprecated_sgx_collateral: Optional[dict[str, str]] = ..., 
                deprecated_tee: Optional[str] = ..., 
                deprecated_version: Optional[str] = ..., 
                enclave_held_data: Optional[bytes] = ..., 
                exp: Optional[datetime] = ..., 
                iat: Optional[datetime] = ..., 
                inittime_claims: Optional[dict[str, str]] = ..., 
                is_debuggable: Optional[bool] = ..., 
                iss: Optional[str] = ..., 
                jti: Optional[str] = ..., 
                mr_enclave: Optional[str] = ..., 
                mr_signer: Optional[str] = ..., 
                nbf: Optional[datetime] = ..., 
                nonce: Optional[str] = ..., 
                policy_claims: Optional[dict[str, str]] = ..., 
                policy_hash: Optional[bytes] = ..., 
                policy_signer: Optional[JsonWebKey] = ..., 
                product_id: Optional[float] = ..., 
                runtime_claims: Optional[dict[str, str]] = ..., 
                sgx_collateral: Optional[dict[str, str]] = ..., 
                svn: Optional[float] = ..., 
                verifier_type: Optional[str] = ..., 
                version: Optional[str] = ..., 
                x_ms_sgx_svn: Optional[float] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.security.attestation.models.AttestationType(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        AZURE_GUEST = "AzureGuest"
        OPEN_ENCLAVE = "OpenEnclave"
        SEV_SNP_VM = "SevSnpVm"
        SGX_ENCLAVE = "SgxEnclave"
        TDX_VM = "TdxVm"
        TPM = "Tpm"


    class azure.security.attestation.models.CertificateModification(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        IS_ABSENT = "IsAbsent"
        IS_PRESENT = "IsPresent"


    class azure.security.attestation.models.DataType(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        BINARY = "Binary"
        JSON = "JSON"


    class azure.security.attestation.models.InitTimeData(_Model):
        data: Optional[bytes]
        data_type: Optional[Union[str, DataType]]

        @overload
        def __init__(
                self, 
                *, 
                data: Optional[bytes] = ..., 
                data_type: Optional[Union[str, DataType]] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.security.attestation.models.JsonWebKey(_Model):
        alg: Optional[str]
        crv: Optional[str]
        d: Optional[str]
        dp: Optional[str]
        dq: Optional[str]
        e: Optional[str]
        k: Optional[str]
        kid: Optional[str]
        kty: str
        n: Optional[str]
        p: Optional[str]
        q: Optional[str]
        qi: Optional[str]
        use: Optional[str]
        x: Optional[str]
        x5_c: Optional[list[str]]
        y: Optional[str]

        @overload
        def __init__(
                self, 
                *, 
                alg: Optional[str] = ..., 
                crv: Optional[str] = ..., 
                d: Optional[str] = ..., 
                dp: Optional[str] = ..., 
                dq: Optional[str] = ..., 
                e: Optional[str] = ..., 
                k: Optional[str] = ..., 
                kid: Optional[str] = ..., 
                kty: str, 
                n: Optional[str] = ..., 
                p: Optional[str] = ..., 
                q: Optional[str] = ..., 
                qi: Optional[str] = ..., 
                use: Optional[str] = ..., 
                x: Optional[str] = ..., 
                x5_c: Optional[list[str]] = ..., 
                y: Optional[str] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.security.attestation.models.JsonWebKeySet(_Model):
        keys_property: Optional[list[JsonWebKey]]

        @overload
        def __init__(
                self, 
                *, 
                keys_property: Optional[list[JsonWebKey]] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.security.attestation.models.OpenIDConfigurationResponse(_Model):
        claims_supported: Optional[list[str]]
        id_token_signing_alg_values_supported: Optional[list[str]]
        issuer: Optional[str]
        jwks_uri: Optional[str]
        response_types_supported: Optional[list[str]]
        revocation_endpoint: Optional[str]

        @overload
        def __init__(
                self, 
                *, 
                claims_supported: Optional[list[str]] = ..., 
                id_token_signing_alg_values_supported: Optional[list[str]] = ..., 
                issuer: Optional[str] = ..., 
                jwks_uri: Optional[str] = ..., 
                response_types_supported: Optional[list[str]] = ..., 
                revocation_endpoint: Optional[str] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.security.attestation.models.PolicyCertificatesModificationResult(_Model):
        certificate_resolution: Optional[Union[str, CertificateModification]]
        certificate_thumbprint: Optional[str]

        @overload
        def __init__(
                self, 
                *, 
                certificate_resolution: Optional[Union[str, CertificateModification]] = ..., 
                certificate_thumbprint: Optional[str] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.security.attestation.models.PolicyCertificatesModifyResponse(_Model):
        token: Optional[str]

        @overload
        def __init__(
                self, 
                *, 
                token: Optional[str] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.security.attestation.models.PolicyCertificatesResponse(_Model):
        token: Optional[str]

        @overload
        def __init__(
                self, 
                *, 
                token: Optional[str] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.security.attestation.models.PolicyCertificatesResult(_Model):
        policy_certificates: Optional[JsonWebKeySet]

        @overload
        def __init__(
                self, 
                *, 
                policy_certificates: Optional[JsonWebKeySet] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.security.attestation.models.PolicyModification(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        REMOVED = "Removed"
        UPDATED = "Updated"


    class azure.security.attestation.models.PolicyResponse(_Model):
        token: Optional[str]

        @overload
        def __init__(
                self, 
                *, 
                token: Optional[str] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.security.attestation.models.PolicyResult(_Model):
        policy: Optional[str]
        policy_resolution: Optional[Union[str, PolicyModification]]
        policy_signer: Optional[JsonWebKey]
        policy_token_hash: Optional[bytes]

        @overload
        def __init__(
                self, 
                *, 
                policy: Optional[str] = ..., 
                policy_resolution: Optional[Union[str, PolicyModification]] = ..., 
                policy_signer: Optional[JsonWebKey] = ..., 
                policy_token_hash: Optional[bytes] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.security.attestation.models.RuntimeData(_Model):
        data: Optional[bytes]
        data_type: Optional[Union[str, DataType]]

        @overload
        def __init__(
                self, 
                *, 
                data: Optional[bytes] = ..., 
                data_type: Optional[Union[str, DataType]] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.security.attestation.models.SealedAttestationResponse(_Model):
        token: Optional[str]

        @overload
        def __init__(
                self, 
                *, 
                token: Optional[str] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.security.attestation.models.SigningCertificatesContentType(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        APPLICATION_JSON = "application/json"
        APPLICATION_JWK_JSON = "application/jwk+json"


    class azure.security.attestation.models.StoredAttestationPolicy(_Model):
        attestation_policy: Optional[bytes]

        @overload
        def __init__(
                self, 
                *, 
                attestation_policy: Optional[bytes] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.security.attestation.models.TcbBaseline(_Model):
        is_selected_tcb: Optional[bool]
        minimum_psw_linux_version: Optional[str]
        minimum_psw_windows_version: Optional[str]
        tcb_evaluation_data_number: Optional[int]
        tcb_identifier: Optional[str]
        tcb_release_date: Optional[datetime]

        @overload
        def __init__(
                self, 
                *, 
                is_selected_tcb: Optional[bool] = ..., 
                minimum_psw_linux_version: Optional[str] = ..., 
                minimum_psw_windows_version: Optional[str] = ..., 
                tcb_evaluation_data_number: Optional[int] = ..., 
                tcb_identifier: Optional[str] = ..., 
                tcb_release_date: Optional[datetime] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.security.attestation.models.TcbBaselineResult(_Model):
        tcb_baselines: Optional[list[TcbBaseline]]

        @overload
        def __init__(
                self, 
                *, 
                tcb_baselines: Optional[list[TcbBaseline]] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.security.attestation.models.TpmAttestationResponse(_Model):
        data: Optional[bytes]

        @overload
        def __init__(
                self, 
                *, 
                data: Optional[bytes] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


namespace azure.security.attestation.operations

    class azure.security.attestation.operations.AttestationOperations:

        def __init__(
                self, 
                *args, 
                **kwargs
            ) -> None: ...

        @overload
        def attest_azure_guest(
                self, 
                *, 
                attestation_info: Optional[str] = ..., 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> SealedAttestationResponse: ...

        @overload
        def attest_azure_guest(
                self, 
                body: AttestAzureGuestRequest, 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> SealedAttestationResponse: ...

        @overload
        def attest_azure_guest(
                self, 
                body: IO[bytes], 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> SealedAttestationResponse: ...

        @overload
        def attest_open_enclave(
                self, 
                *, 
                content_type: str = "application/json", 
                draft_policy_for_attestation: Optional[str] = ..., 
                init_time_data: Optional[InitTimeData] = ..., 
                nonce: Optional[str] = ..., 
                report: Optional[bytes] = ..., 
                runtime_data: Optional[RuntimeData] = ..., 
                **kwargs: Any
            ) -> AttestationResponse: ...

        @overload
        def attest_open_enclave(
                self, 
                body: AttestOpenEnclaveRequest1, 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> AttestationResponse: ...

        @overload
        def attest_open_enclave(
                self, 
                body: IO[bytes], 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> AttestationResponse: ...

        @overload
        def attest_sev_snp_vm(
                self, 
                *, 
                content_type: str = "application/json", 
                draft_policy_for_attestation: Optional[str] = ..., 
                init_time_data: Optional[InitTimeData] = ..., 
                nonce: Optional[str] = ..., 
                report: Optional[str] = ..., 
                runtime_data: Optional[RuntimeData] = ..., 
                **kwargs: Any
            ) -> AttestationResponse: ...

        @overload
        def attest_sev_snp_vm(
                self, 
                body: AttestSevSnpVmRequest, 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> AttestationResponse: ...

        @overload
        def attest_sev_snp_vm(
                self, 
                body: IO[bytes], 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> AttestationResponse: ...

        @overload
        def attest_sgx_enclave(
                self, 
                *, 
                content_type: str = "application/json", 
                draft_policy_for_attestation: Optional[str] = ..., 
                init_time_data: Optional[InitTimeData] = ..., 
                nonce: Optional[str] = ..., 
                quote: Optional[bytes] = ..., 
                runtime_data: Optional[RuntimeData] = ..., 
                **kwargs: Any
            ) -> AttestationResponse: ...

        @overload
        def attest_sgx_enclave(
                self, 
                body: AttestSgxEnclaveRequest1, 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> AttestationResponse: ...

        @overload
        def attest_sgx_enclave(
                self, 
                body: IO[bytes], 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> AttestationResponse: ...

        @overload
        def attest_tdx_vm(
                self, 
                *, 
                content_type: str = "application/json", 
                init_time_data: Optional[InitTimeData] = ..., 
                nonce: Optional[str] = ..., 
                quote: Optional[bytes] = ..., 
                runtime_data: Optional[RuntimeData] = ..., 
                **kwargs: Any
            ) -> AttestationResponse: ...

        @overload
        def attest_tdx_vm(
                self, 
                body: AttestTdxVmRequest, 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> AttestationResponse: ...

        @overload
        def attest_tdx_vm(
                self, 
                body: IO[bytes], 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> AttestationResponse: ...

        @overload
        def attest_tpm(
                self, 
                *, 
                content_type: str = "application/json", 
                data: Optional[bytes] = ..., 
                **kwargs: Any
            ) -> TpmAttestationResponse: ...

        @overload
        def attest_tpm(
                self, 
                body: AttestTpmRequest, 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> TpmAttestationResponse: ...

        @overload
        def attest_tpm(
                self, 
                body: IO[bytes], 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> TpmAttestationResponse: ...


    class azure.security.attestation.operations.MetadataConfigurationOperations:

        def __init__(
                self, 
                *args, 
                **kwargs
            ) -> None: ...

        @distributed_trace
        def get(self, **kwargs: Any) -> OpenIDConfigurationResponse: ...


    class azure.security.attestation.operations.PolicyCertificatesOperations:

        def __init__(
                self, 
                *args, 
                **kwargs
            ) -> None: ...

        @overload
        def add(
                self, 
                *, 
                content_type: str = "application/json", 
                policy_certificate_to_add: str, 
                **kwargs: Any
            ) -> PolicyCertificatesModifyResponse: ...

        @overload
        def add(
                self, 
                body: AddRequest, 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> PolicyCertificatesModifyResponse: ...

        @overload
        def add(
                self, 
                body: IO[bytes], 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> PolicyCertificatesModifyResponse: ...

        @distributed_trace
        def get(self, **kwargs: Any) -> PolicyCertificatesResponse: ...

        @overload
        def remove(
                self, 
                *, 
                content_type: str = "application/json", 
                policy_certificate_to_remove: str, 
                **kwargs: Any
            ) -> PolicyCertificatesModifyResponse: ...

        @overload
        def remove(
                self, 
                body: RemoveRequest, 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> PolicyCertificatesModifyResponse: ...

        @overload
        def remove(
                self, 
                body: IO[bytes], 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> PolicyCertificatesModifyResponse: ...


    class azure.security.attestation.operations.PolicyOperations:

        def __init__(
                self, 
                *args, 
                **kwargs
            ) -> None: ...

        @distributed_trace
        def get(
                self, 
                attestation_type: Union[str, AttestationType], 
                **kwargs: Any
            ) -> PolicyResponse: ...

        @distributed_trace
        def reset(
                self, 
                attestation_type: Union[str, AttestationType], 
                policy_jws: str, 
                **kwargs: Any
            ) -> PolicyResponse: ...

        @distributed_trace
        def set(
                self, 
                attestation_type: Union[str, AttestationType], 
                new_attestation_policy: str, 
                **kwargs: Any
            ) -> PolicyResponse: ...


    class azure.security.attestation.operations.SigningCertificatesOperations:

        def __init__(
                self, 
                *args, 
                **kwargs
            ) -> None: ...

        @distributed_trace
        def get(self, **kwargs: Any) -> JsonWebKeySet: ...


    class azure.security.attestation.operations.TcbBaselinesOperations:

        def __init__(
                self, 
                *args, 
                **kwargs
            ) -> None: ...

        @distributed_trace
        @api_version_validation(params_added_on={'2027-01-01-preview': ['baseline_version']}, api_versions_list=['2025-06-01', '2027-01-01-preview'])
        def get(
                self, 
                attestation_type: Union[str, AttestationType], 
                *, 
                baseline_version: Optional[str] = ..., 
                **kwargs: Any
            ) -> TcbBaselineResult: ...


namespace azure.security.attestation.types

    class azure.security.attestation.types.AddRequest(TypedDict, total=False):
        key "policyCertificateToAdd": Required[str]
        policyCertificateToAdd: str


    class azure.security.attestation.types.AttestAzureGuestRequest(TypedDict, total=False):
        key "attestationInfo": str
        attestationInfo: str


    class azure.security.attestation.types.AttestOpenEnclaveRequest1(TypedDict, total=False):
        key "draftPolicyForAttestation": str
        key "initTimeData": ForwardRef('InitTimeData', module='types')
        key "nonce": str
        key "report": str
        key "runtimeData": ForwardRef('RuntimeData', module='types')
        draftPolicyForAttestation: str
        initTimeData: InitTimeData
        nonce: str
        report: str
        runtimeData: RuntimeData


    class azure.security.attestation.types.AttestSevSnpVmRequest(TypedDict, total=False):
        key "draftPolicyForAttestation": str
        key "initTimeData": ForwardRef('InitTimeData', module='types')
        key "nonce": str
        key "report": str
        key "runtimeData": ForwardRef('RuntimeData', module='types')
        draftPolicyForAttestation: str
        initTimeData: InitTimeData
        nonce: str
        report: str
        runtimeData: RuntimeData


    class azure.security.attestation.types.AttestSgxEnclaveRequest1(TypedDict, total=False):
        key "draftPolicyForAttestation": str
        key "initTimeData": ForwardRef('InitTimeData', module='types')
        key "nonce": str
        key "quote": str
        key "runtimeData": ForwardRef('RuntimeData', module='types')
        draftPolicyForAttestation: str
        initTimeData: InitTimeData
        nonce: str
        quote: str
        runtimeData: RuntimeData


    class azure.security.attestation.types.AttestTdxVmRequest(TypedDict, total=False):
        key "initTimeData": ForwardRef('InitTimeData', module='types')
        key "nonce": str
        key "quote": str
        key "runtimeData": ForwardRef('RuntimeData', module='types')
        initTimeData: InitTimeData
        nonce: str
        quote: str
        runtimeData: RuntimeData


    class azure.security.attestation.types.AttestTpmRequest(TypedDict, total=False):
        key "data": str
        data: str


    class azure.security.attestation.types.InitTimeData(TypedDict, total=False):
        key "data": str
        key "dataType": Union[str, DataType]
        data: str
        dataType: Union[str, DataType]


    class azure.security.attestation.types.RemoveRequest(TypedDict, total=False):
        key "policyCertificateToRemove": Required[str]
        policyCertificateToRemove: str


    class azure.security.attestation.types.RuntimeData(TypedDict, total=False):
        key "data": str
        key "dataType": Union[str, DataType]
        data: str
        dataType: Union[str, DataType]


```