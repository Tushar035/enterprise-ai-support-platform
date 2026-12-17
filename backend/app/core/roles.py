from enum import Enum


class UserRole(str, Enum):
    TENANT_ADMIN = "tenant_admin"
    SUPPORT_AGENT = "support_agent"
    CUSTOMER = "customer"