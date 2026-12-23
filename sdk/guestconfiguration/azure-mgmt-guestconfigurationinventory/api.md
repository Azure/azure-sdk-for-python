```py
namespace azure.mgmt.guestconfigurationinventory

    class azure.mgmt.guestconfigurationinventory.GuestConfigurationInventoryMgmtClient: implements ContextManager 
        arc_applications: ArcApplicationsOperations
        arc_certificates: ArcCertificatesOperations
        arc_device_infos: ArcDeviceInfosOperations
        arc_firmware_resources: ArcFirmwareResourcesOperations
        arc_groups: ArcGroupsOperations
        arc_services: ArcServicesOperations
        arc_users: ArcUsersOperations
        arc_windows_roles: ArcWindowsRolesOperations
        operations: Operations
        vm_applications: VmApplicationsOperations
        vm_certificates: VmCertificatesOperations
        vm_device_infos: VmDeviceInfosOperations
        vm_firmware_resources: VmFirmwareResourcesOperations
        vm_groups: VmGroupsOperations
        vm_services: VmServicesOperations
        vm_users: VmUsersOperations
        vm_windows_roles: VmWindowsRolesOperations

        def __init__(
                self, 
                credential: TokenCredential, 
                subscription_id: str, 
                base_url: Optional[str] = None, 
                *, 
                api_version: str = ..., 
                cloud_setting: Optional[AzureClouds] = ..., 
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


namespace azure.mgmt.guestconfigurationinventory.aio

    class azure.mgmt.guestconfigurationinventory.aio.GuestConfigurationInventoryMgmtClient: implements AsyncContextManager 
        arc_applications: ArcApplicationsOperations
        arc_certificates: ArcCertificatesOperations
        arc_device_infos: ArcDeviceInfosOperations
        arc_firmware_resources: ArcFirmwareResourcesOperations
        arc_groups: ArcGroupsOperations
        arc_services: ArcServicesOperations
        arc_users: ArcUsersOperations
        arc_windows_roles: ArcWindowsRolesOperations
        operations: Operations
        vm_applications: VmApplicationsOperations
        vm_certificates: VmCertificatesOperations
        vm_device_infos: VmDeviceInfosOperations
        vm_firmware_resources: VmFirmwareResourcesOperations
        vm_groups: VmGroupsOperations
        vm_services: VmServicesOperations
        vm_users: VmUsersOperations
        vm_windows_roles: VmWindowsRolesOperations

        def __init__(
                self, 
                credential: AsyncTokenCredential, 
                subscription_id: str, 
                base_url: Optional[str] = None, 
                *, 
                api_version: str = ..., 
                cloud_setting: Optional[AzureClouds] = ..., 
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


namespace azure.mgmt.guestconfigurationinventory.aio.operations

    class azure.mgmt.guestconfigurationinventory.aio.operations.ArcApplicationsOperations:

        def __init__(
                self, 
                *args, 
                **kwargs
            ) -> None: ...

        @distributed_trace_async
        async def get(
                self, 
                resource_group_name: str, 
                machine_name: str, 
                application_name: str, 
                **kwargs: Any
            ) -> Application: ...

        @distributed_trace
        def list(
                self, 
                resource_group_name: str, 
                machine_name: str, 
                **kwargs: Any
            ) -> AsyncItemPaged[Application]: ...


    class azure.mgmt.guestconfigurationinventory.aio.operations.ArcCertificatesOperations:

        def __init__(
                self, 
                *args, 
                **kwargs
            ) -> None: ...

        @distributed_trace_async
        async def get(
                self, 
                resource_group_name: str, 
                machine_name: str, 
                certificate_name: str, 
                **kwargs: Any
            ) -> Certificate: ...

        @distributed_trace
        def list(
                self, 
                resource_group_name: str, 
                machine_name: str, 
                **kwargs: Any
            ) -> AsyncItemPaged[Certificate]: ...


    class azure.mgmt.guestconfigurationinventory.aio.operations.ArcDeviceInfosOperations:

        def __init__(
                self, 
                *args, 
                **kwargs
            ) -> None: ...

        @distributed_trace_async
        async def get(
                self, 
                resource_group_name: str, 
                machine_name: str, 
                device_info_name: str, 
                **kwargs: Any
            ) -> DeviceInfo: ...

        @distributed_trace
        def list(
                self, 
                resource_group_name: str, 
                machine_name: str, 
                **kwargs: Any
            ) -> AsyncItemPaged[DeviceInfo]: ...


    class azure.mgmt.guestconfigurationinventory.aio.operations.ArcFirmwareResourcesOperations:

        def __init__(
                self, 
                *args, 
                **kwargs
            ) -> None: ...

        @distributed_trace_async
        async def get(
                self, 
                resource_group_name: str, 
                machine_name: str, 
                firmware_resource_name: str, 
                **kwargs: Any
            ) -> FirmwareResource: ...

        @distributed_trace
        def list(
                self, 
                resource_group_name: str, 
                machine_name: str, 
                **kwargs: Any
            ) -> AsyncItemPaged[FirmwareResource]: ...


    class azure.mgmt.guestconfigurationinventory.aio.operations.ArcGroupsOperations:

        def __init__(
                self, 
                *args, 
                **kwargs
            ) -> None: ...

        @distributed_trace_async
        async def get(
                self, 
                resource_group_name: str, 
                machine_name: str, 
                group_name: str, 
                **kwargs: Any
            ) -> Group: ...

        @distributed_trace
        def list(
                self, 
                resource_group_name: str, 
                machine_name: str, 
                **kwargs: Any
            ) -> AsyncItemPaged[Group]: ...


    class azure.mgmt.guestconfigurationinventory.aio.operations.ArcServicesOperations:

        def __init__(
                self, 
                *args, 
                **kwargs
            ) -> None: ...

        @distributed_trace_async
        async def get(
                self, 
                resource_group_name: str, 
                machine_name: str, 
                service_name: str, 
                **kwargs: Any
            ) -> Service: ...

        @distributed_trace
        def list(
                self, 
                resource_group_name: str, 
                machine_name: str, 
                **kwargs: Any
            ) -> AsyncItemPaged[Service]: ...


    class azure.mgmt.guestconfigurationinventory.aio.operations.ArcUsersOperations:

        def __init__(
                self, 
                *args, 
                **kwargs
            ) -> None: ...

        @distributed_trace_async
        async def get(
                self, 
                resource_group_name: str, 
                machine_name: str, 
                user_name: str, 
                **kwargs: Any
            ) -> User: ...

        @distributed_trace
        def list(
                self, 
                resource_group_name: str, 
                machine_name: str, 
                **kwargs: Any
            ) -> AsyncItemPaged[User]: ...


    class azure.mgmt.guestconfigurationinventory.aio.operations.ArcWindowsRolesOperations:

        def __init__(
                self, 
                *args, 
                **kwargs
            ) -> None: ...

        @distributed_trace_async
        async def get(
                self, 
                resource_group_name: str, 
                machine_name: str, 
                windows_role_name: str, 
                **kwargs: Any
            ) -> WindowsRole: ...

        @distributed_trace
        def list(
                self, 
                resource_group_name: str, 
                machine_name: str, 
                **kwargs: Any
            ) -> AsyncItemPaged[WindowsRole]: ...


    class azure.mgmt.guestconfigurationinventory.aio.operations.Operations:

        def __init__(
                self, 
                *args, 
                **kwargs
            ) -> None: ...

        @distributed_trace
        def list(self, **kwargs: Any) -> AsyncItemPaged[Operation]: ...


    class azure.mgmt.guestconfigurationinventory.aio.operations.VmApplicationsOperations:

        def __init__(
                self, 
                *args, 
                **kwargs
            ) -> None: ...

        @distributed_trace_async
        async def get(
                self, 
                resource_group_name: str, 
                vm_name: str, 
                application_name: str, 
                **kwargs: Any
            ) -> Application: ...

        @distributed_trace
        def list(
                self, 
                resource_group_name: str, 
                vm_name: str, 
                **kwargs: Any
            ) -> AsyncItemPaged[Application]: ...


    class azure.mgmt.guestconfigurationinventory.aio.operations.VmCertificatesOperations:

        def __init__(
                self, 
                *args, 
                **kwargs
            ) -> None: ...

        @distributed_trace_async
        async def get(
                self, 
                resource_group_name: str, 
                vm_name: str, 
                certificate_name: str, 
                **kwargs: Any
            ) -> Certificate: ...

        @distributed_trace
        def list(
                self, 
                resource_group_name: str, 
                vm_name: str, 
                **kwargs: Any
            ) -> AsyncItemPaged[Certificate]: ...


    class azure.mgmt.guestconfigurationinventory.aio.operations.VmDeviceInfosOperations:

        def __init__(
                self, 
                *args, 
                **kwargs
            ) -> None: ...

        @distributed_trace_async
        async def get(
                self, 
                resource_group_name: str, 
                vm_name: str, 
                device_info_name: str, 
                **kwargs: Any
            ) -> DeviceInfo: ...

        @distributed_trace
        def list(
                self, 
                resource_group_name: str, 
                vm_name: str, 
                **kwargs: Any
            ) -> AsyncItemPaged[DeviceInfo]: ...


    class azure.mgmt.guestconfigurationinventory.aio.operations.VmFirmwareResourcesOperations:

        def __init__(
                self, 
                *args, 
                **kwargs
            ) -> None: ...

        @distributed_trace_async
        async def get(
                self, 
                resource_group_name: str, 
                vm_name: str, 
                firmware_resource_name: str, 
                **kwargs: Any
            ) -> FirmwareResource: ...

        @distributed_trace
        def list(
                self, 
                resource_group_name: str, 
                vm_name: str, 
                **kwargs: Any
            ) -> AsyncItemPaged[FirmwareResource]: ...


    class azure.mgmt.guestconfigurationinventory.aio.operations.VmGroupsOperations:

        def __init__(
                self, 
                *args, 
                **kwargs
            ) -> None: ...

        @distributed_trace_async
        async def get(
                self, 
                resource_group_name: str, 
                vm_name: str, 
                group_name: str, 
                **kwargs: Any
            ) -> Group: ...

        @distributed_trace
        def list(
                self, 
                resource_group_name: str, 
                vm_name: str, 
                **kwargs: Any
            ) -> AsyncItemPaged[Group]: ...


    class azure.mgmt.guestconfigurationinventory.aio.operations.VmServicesOperations:

        def __init__(
                self, 
                *args, 
                **kwargs
            ) -> None: ...

        @distributed_trace_async
        async def get(
                self, 
                resource_group_name: str, 
                vm_name: str, 
                service_name: str, 
                **kwargs: Any
            ) -> Service: ...

        @distributed_trace
        def list(
                self, 
                resource_group_name: str, 
                vm_name: str, 
                **kwargs: Any
            ) -> AsyncItemPaged[Service]: ...


    class azure.mgmt.guestconfigurationinventory.aio.operations.VmUsersOperations:

        def __init__(
                self, 
                *args, 
                **kwargs
            ) -> None: ...

        @distributed_trace_async
        async def get(
                self, 
                resource_group_name: str, 
                vm_name: str, 
                user_name: str, 
                **kwargs: Any
            ) -> User: ...

        @distributed_trace
        def list(
                self, 
                resource_group_name: str, 
                vm_name: str, 
                **kwargs: Any
            ) -> AsyncItemPaged[User]: ...


    class azure.mgmt.guestconfigurationinventory.aio.operations.VmWindowsRolesOperations:

        def __init__(
                self, 
                *args, 
                **kwargs
            ) -> None: ...

        @distributed_trace_async
        async def get(
                self, 
                resource_group_name: str, 
                vm_name: str, 
                windows_role_name: str, 
                **kwargs: Any
            ) -> WindowsRole: ...

        @distributed_trace
        def list(
                self, 
                resource_group_name: str, 
                vm_name: str, 
                **kwargs: Any
            ) -> AsyncItemPaged[WindowsRole]: ...


namespace azure.mgmt.guestconfigurationinventory.models

    class azure.mgmt.guestconfigurationinventory.models.ActionType(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        INTERNAL = "Internal"


    class azure.mgmt.guestconfigurationinventory.models.Application(ExtensionResource):
        id: str
        name: str
        properties: Optional[ApplicationProperties]
        system_data: SystemData
        type: str

        @overload
        def __init__(
                self, 
                *, 
                properties: Optional[ApplicationProperties] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.mgmt.guestconfigurationinventory.models.ApplicationProperties(_Model):
        application_type: Optional[str]
        architecture: Optional[str]
        description: Optional[str]
        display_name: Optional[str]
        install_date: Optional[datetime]
        install_location: Optional[str]
        install_source: Optional[str]
        last_observed_at: Optional[datetime]
        package_code: Optional[str]
        package_source: Optional[str]
        product_code: Optional[str]
        publisher: Optional[str]
        uninstall_string: Optional[str]
        url: Optional[str]
        version: Optional[str]


    class azure.mgmt.guestconfigurationinventory.models.Certificate(ExtensionResource):
        id: str
        name: str
        properties: Optional[CertificateProperties]
        system_data: SystemData
        type: str

        @overload
        def __init__(
                self, 
                *, 
                properties: Optional[CertificateProperties] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.mgmt.guestconfigurationinventory.models.CertificateProperties(_Model):
        eku: Optional[list[str]]
        has_private_key: Optional[bool]
        issuer: Optional[str]
        key_algorithm: Optional[str]
        key_size: Optional[int]
        key_usage: Optional[list[str]]
        last_observed_at: Optional[datetime]
        not_after: Optional[datetime]
        not_before: Optional[datetime]
        san: Optional[list[str]]
        serial_number: Optional[str]
        subject: Optional[str]
        thumbprint: Optional[str]


    class azure.mgmt.guestconfigurationinventory.models.CreatedByType(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        APPLICATION = "Application"
        KEY = "Key"
        MANAGED_IDENTITY = "ManagedIdentity"
        USER = "User"


    class azure.mgmt.guestconfigurationinventory.models.DeviceInfo(ExtensionResource):
        id: str
        name: str
        properties: Optional[DeviceInfoProperties]
        system_data: SystemData
        type: str

        @overload
        def __init__(
                self, 
                *, 
                properties: Optional[DeviceInfoProperties] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.mgmt.guestconfigurationinventory.models.DeviceInfoProperties(_Model):
        bios_release_date: Optional[datetime]
        bios_version: Optional[str]
        last_observed_at: Optional[datetime]
        system_manufacturer: Optional[str]
        system_product_name: Optional[str]


    class azure.mgmt.guestconfigurationinventory.models.ErrorAdditionalInfo(_Model):
        info: Optional[Any]
        type: Optional[str]


    class azure.mgmt.guestconfigurationinventory.models.ErrorDetail(_Model):
        additional_info: Optional[list[ErrorAdditionalInfo]]
        code: Optional[str]
        details: Optional[list[ErrorDetail]]
        message: Optional[str]
        target: Optional[str]


    class azure.mgmt.guestconfigurationinventory.models.ErrorResponse(_Model):
        error: Optional[ErrorDetail]

        @overload
        def __init__(
                self, 
                *, 
                error: Optional[ErrorDetail] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.mgmt.guestconfigurationinventory.models.ExtensionResource(Resource):
        id: str
        name: str
        system_data: SystemData
        type: str


    class azure.mgmt.guestconfigurationinventory.models.FirmwareResource(ExtensionResource):
        id: str
        name: str
        properties: Optional[FirmwareResourceProperties]
        system_data: SystemData
        type: str

        @overload
        def __init__(
                self, 
                *, 
                properties: Optional[FirmwareResourceProperties] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.mgmt.guestconfigurationinventory.models.FirmwareResourceProperties(_Model):
        firmware_classes: Optional[list[str]]
        last_observed_at: Optional[datetime]


    class azure.mgmt.guestconfigurationinventory.models.Group(ExtensionResource):
        id: str
        name: str
        properties: Optional[GroupProperties]
        system_data: SystemData
        type: str

        @overload
        def __init__(
                self, 
                *, 
                properties: Optional[GroupProperties] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.mgmt.guestconfigurationinventory.models.GroupProperties(_Model):
        comment: Optional[str]
        group_id: Optional[str]
        last_observed_at: Optional[datetime]
        local_account: Optional[bool]
        members: Optional[list[str]]


    class azure.mgmt.guestconfigurationinventory.models.Operation(_Model):
        action_type: Optional[Union[str, ActionType]]
        display: Optional[OperationDisplay]
        is_data_action: Optional[bool]
        name: Optional[str]
        origin: Optional[Union[str, Origin]]

        @overload
        def __init__(
                self, 
                *, 
                display: Optional[OperationDisplay] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.mgmt.guestconfigurationinventory.models.OperationDisplay(_Model):
        description: Optional[str]
        operation: Optional[str]
        provider: Optional[str]
        resource: Optional[str]


    class azure.mgmt.guestconfigurationinventory.models.Origin(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        SYSTEM = "system"
        USER = "user"
        USER_SYSTEM = "user,system"


    class azure.mgmt.guestconfigurationinventory.models.Resource(_Model):
        id: Optional[str]
        name: Optional[str]
        system_data: Optional[SystemData]
        type: Optional[str]


    class azure.mgmt.guestconfigurationinventory.models.Service(ExtensionResource):
        id: str
        name: str
        properties: Optional[ServiceProperties]
        system_data: SystemData
        type: str

        @overload
        def __init__(
                self, 
                *, 
                properties: Optional[ServiceProperties] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.mgmt.guestconfigurationinventory.models.ServiceProperties(_Model):
        accept_pause: Optional[bool]
        accept_stop: Optional[bool]
        check_point: Optional[int]
        delayed_auto_start: Optional[bool]
        description: Optional[str]
        desktop_interact: Optional[bool]
        display_name: Optional[str]
        error_control: Optional[str]
        exit_code: Optional[int]
        last_observed_at: Optional[datetime]
        path_name: Optional[str]
        process_id: Optional[int]
        service_type: Optional[str]
        start_type: Optional[str]
        started: Optional[bool]
        state: Optional[str]
        status: Optional[str]
        user_name: Optional[str]


    class azure.mgmt.guestconfigurationinventory.models.SystemData(_Model):
        created_at: Optional[datetime]
        created_by: Optional[str]
        created_by_type: Optional[Union[str, CreatedByType]]
        last_modified_at: Optional[datetime]
        last_modified_by: Optional[str]
        last_modified_by_type: Optional[Union[str, CreatedByType]]

        @overload
        def __init__(
                self, 
                *, 
                created_at: Optional[datetime] = ..., 
                created_by: Optional[str] = ..., 
                created_by_type: Optional[Union[str, CreatedByType]] = ..., 
                last_modified_at: Optional[datetime] = ..., 
                last_modified_by: Optional[str] = ..., 
                last_modified_by_type: Optional[Union[str, CreatedByType]] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.mgmt.guestconfigurationinventory.models.User(ExtensionResource):
        id: str
        name: str
        properties: Optional[UserProperties]
        system_data: SystemData
        type: str

        @overload
        def __init__(
                self, 
                *, 
                properties: Optional[UserProperties] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.mgmt.guestconfigurationinventory.models.UserProperties(_Model):
        account_expires: Optional[datetime]
        description: Optional[str]
        domain: Optional[str]
        enabled: Optional[bool]
        full_name: Optional[str]
        last_observed_at: Optional[datetime]
        lockout: Optional[bool]
        password_expires: Optional[bool]
        password_expires_in_utc: Optional[datetime]
        password_last_set: Optional[datetime]
        password_required: Optional[bool]
        sid: Optional[str]
        user_password_change_permission: Optional[bool]


    class azure.mgmt.guestconfigurationinventory.models.WindowsRole(ExtensionResource):
        id: str
        name: str
        properties: Optional[WindowsRoleProperties]
        system_data: SystemData
        type: str

        @overload
        def __init__(
                self, 
                *, 
                properties: Optional[WindowsRoleProperties] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.mgmt.guestconfigurationinventory.models.WindowsRoleProperties(_Model):
        depends_on: Optional[list[str]]
        description: Optional[str]
        display_name: Optional[str]
        installed_state: Optional[str]
        last_observed_at: Optional[datetime]
        parent_role: Optional[str]
        path: Optional[str]
        sub_features: Optional[list[str]]


namespace azure.mgmt.guestconfigurationinventory.operations

    class azure.mgmt.guestconfigurationinventory.operations.ArcApplicationsOperations:

        def __init__(
                self, 
                *args, 
                **kwargs
            ) -> None: ...

        @distributed_trace
        def get(
                self, 
                resource_group_name: str, 
                machine_name: str, 
                application_name: str, 
                **kwargs: Any
            ) -> Application: ...

        @distributed_trace
        def list(
                self, 
                resource_group_name: str, 
                machine_name: str, 
                **kwargs: Any
            ) -> ItemPaged[Application]: ...


    class azure.mgmt.guestconfigurationinventory.operations.ArcCertificatesOperations:

        def __init__(
                self, 
                *args, 
                **kwargs
            ) -> None: ...

        @distributed_trace
        def get(
                self, 
                resource_group_name: str, 
                machine_name: str, 
                certificate_name: str, 
                **kwargs: Any
            ) -> Certificate: ...

        @distributed_trace
        def list(
                self, 
                resource_group_name: str, 
                machine_name: str, 
                **kwargs: Any
            ) -> ItemPaged[Certificate]: ...


    class azure.mgmt.guestconfigurationinventory.operations.ArcDeviceInfosOperations:

        def __init__(
                self, 
                *args, 
                **kwargs
            ) -> None: ...

        @distributed_trace
        def get(
                self, 
                resource_group_name: str, 
                machine_name: str, 
                device_info_name: str, 
                **kwargs: Any
            ) -> DeviceInfo: ...

        @distributed_trace
        def list(
                self, 
                resource_group_name: str, 
                machine_name: str, 
                **kwargs: Any
            ) -> ItemPaged[DeviceInfo]: ...


    class azure.mgmt.guestconfigurationinventory.operations.ArcFirmwareResourcesOperations:

        def __init__(
                self, 
                *args, 
                **kwargs
            ) -> None: ...

        @distributed_trace
        def get(
                self, 
                resource_group_name: str, 
                machine_name: str, 
                firmware_resource_name: str, 
                **kwargs: Any
            ) -> FirmwareResource: ...

        @distributed_trace
        def list(
                self, 
                resource_group_name: str, 
                machine_name: str, 
                **kwargs: Any
            ) -> ItemPaged[FirmwareResource]: ...


    class azure.mgmt.guestconfigurationinventory.operations.ArcGroupsOperations:

        def __init__(
                self, 
                *args, 
                **kwargs
            ) -> None: ...

        @distributed_trace
        def get(
                self, 
                resource_group_name: str, 
                machine_name: str, 
                group_name: str, 
                **kwargs: Any
            ) -> Group: ...

        @distributed_trace
        def list(
                self, 
                resource_group_name: str, 
                machine_name: str, 
                **kwargs: Any
            ) -> ItemPaged[Group]: ...


    class azure.mgmt.guestconfigurationinventory.operations.ArcServicesOperations:

        def __init__(
                self, 
                *args, 
                **kwargs
            ) -> None: ...

        @distributed_trace
        def get(
                self, 
                resource_group_name: str, 
                machine_name: str, 
                service_name: str, 
                **kwargs: Any
            ) -> Service: ...

        @distributed_trace
        def list(
                self, 
                resource_group_name: str, 
                machine_name: str, 
                **kwargs: Any
            ) -> ItemPaged[Service]: ...


    class azure.mgmt.guestconfigurationinventory.operations.ArcUsersOperations:

        def __init__(
                self, 
                *args, 
                **kwargs
            ) -> None: ...

        @distributed_trace
        def get(
                self, 
                resource_group_name: str, 
                machine_name: str, 
                user_name: str, 
                **kwargs: Any
            ) -> User: ...

        @distributed_trace
        def list(
                self, 
                resource_group_name: str, 
                machine_name: str, 
                **kwargs: Any
            ) -> ItemPaged[User]: ...


    class azure.mgmt.guestconfigurationinventory.operations.ArcWindowsRolesOperations:

        def __init__(
                self, 
                *args, 
                **kwargs
            ) -> None: ...

        @distributed_trace
        def get(
                self, 
                resource_group_name: str, 
                machine_name: str, 
                windows_role_name: str, 
                **kwargs: Any
            ) -> WindowsRole: ...

        @distributed_trace
        def list(
                self, 
                resource_group_name: str, 
                machine_name: str, 
                **kwargs: Any
            ) -> ItemPaged[WindowsRole]: ...


    class azure.mgmt.guestconfigurationinventory.operations.Operations:

        def __init__(
                self, 
                *args, 
                **kwargs
            ) -> None: ...

        @distributed_trace
        def list(self, **kwargs: Any) -> ItemPaged[Operation]: ...


    class azure.mgmt.guestconfigurationinventory.operations.VmApplicationsOperations:

        def __init__(
                self, 
                *args, 
                **kwargs
            ) -> None: ...

        @distributed_trace
        def get(
                self, 
                resource_group_name: str, 
                vm_name: str, 
                application_name: str, 
                **kwargs: Any
            ) -> Application: ...

        @distributed_trace
        def list(
                self, 
                resource_group_name: str, 
                vm_name: str, 
                **kwargs: Any
            ) -> ItemPaged[Application]: ...


    class azure.mgmt.guestconfigurationinventory.operations.VmCertificatesOperations:

        def __init__(
                self, 
                *args, 
                **kwargs
            ) -> None: ...

        @distributed_trace
        def get(
                self, 
                resource_group_name: str, 
                vm_name: str, 
                certificate_name: str, 
                **kwargs: Any
            ) -> Certificate: ...

        @distributed_trace
        def list(
                self, 
                resource_group_name: str, 
                vm_name: str, 
                **kwargs: Any
            ) -> ItemPaged[Certificate]: ...


    class azure.mgmt.guestconfigurationinventory.operations.VmDeviceInfosOperations:

        def __init__(
                self, 
                *args, 
                **kwargs
            ) -> None: ...

        @distributed_trace
        def get(
                self, 
                resource_group_name: str, 
                vm_name: str, 
                device_info_name: str, 
                **kwargs: Any
            ) -> DeviceInfo: ...

        @distributed_trace
        def list(
                self, 
                resource_group_name: str, 
                vm_name: str, 
                **kwargs: Any
            ) -> ItemPaged[DeviceInfo]: ...


    class azure.mgmt.guestconfigurationinventory.operations.VmFirmwareResourcesOperations:

        def __init__(
                self, 
                *args, 
                **kwargs
            ) -> None: ...

        @distributed_trace
        def get(
                self, 
                resource_group_name: str, 
                vm_name: str, 
                firmware_resource_name: str, 
                **kwargs: Any
            ) -> FirmwareResource: ...

        @distributed_trace
        def list(
                self, 
                resource_group_name: str, 
                vm_name: str, 
                **kwargs: Any
            ) -> ItemPaged[FirmwareResource]: ...


    class azure.mgmt.guestconfigurationinventory.operations.VmGroupsOperations:

        def __init__(
                self, 
                *args, 
                **kwargs
            ) -> None: ...

        @distributed_trace
        def get(
                self, 
                resource_group_name: str, 
                vm_name: str, 
                group_name: str, 
                **kwargs: Any
            ) -> Group: ...

        @distributed_trace
        def list(
                self, 
                resource_group_name: str, 
                vm_name: str, 
                **kwargs: Any
            ) -> ItemPaged[Group]: ...


    class azure.mgmt.guestconfigurationinventory.operations.VmServicesOperations:

        def __init__(
                self, 
                *args, 
                **kwargs
            ) -> None: ...

        @distributed_trace
        def get(
                self, 
                resource_group_name: str, 
                vm_name: str, 
                service_name: str, 
                **kwargs: Any
            ) -> Service: ...

        @distributed_trace
        def list(
                self, 
                resource_group_name: str, 
                vm_name: str, 
                **kwargs: Any
            ) -> ItemPaged[Service]: ...


    class azure.mgmt.guestconfigurationinventory.operations.VmUsersOperations:

        def __init__(
                self, 
                *args, 
                **kwargs
            ) -> None: ...

        @distributed_trace
        def get(
                self, 
                resource_group_name: str, 
                vm_name: str, 
                user_name: str, 
                **kwargs: Any
            ) -> User: ...

        @distributed_trace
        def list(
                self, 
                resource_group_name: str, 
                vm_name: str, 
                **kwargs: Any
            ) -> ItemPaged[User]: ...


    class azure.mgmt.guestconfigurationinventory.operations.VmWindowsRolesOperations:

        def __init__(
                self, 
                *args, 
                **kwargs
            ) -> None: ...

        @distributed_trace
        def get(
                self, 
                resource_group_name: str, 
                vm_name: str, 
                windows_role_name: str, 
                **kwargs: Any
            ) -> WindowsRole: ...

        @distributed_trace
        def list(
                self, 
                resource_group_name: str, 
                vm_name: str, 
                **kwargs: Any
            ) -> ItemPaged[WindowsRole]: ...


```