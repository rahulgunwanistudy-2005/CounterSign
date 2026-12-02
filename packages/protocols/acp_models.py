# Generated from the ACP 2026-04-17 OpenAPI document by tools/generate_acp_models.sh.

from __future__ import annotations

from enum import StrEnum
from typing import Annotated, Any, Literal

from pydantic import (
    AnyUrl,
    AwareDatetime,
    BaseModel,
    ConfigDict,
    EmailStr,
    Field,
    RootModel,
)


class Address(BaseModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    name: Annotated[str, Field(description='Recipient name for this address')]
    line_one: Annotated[str, Field(description='Primary street address line')]
    line_two: Annotated[
        str | None, Field(description='Secondary address line (apartment, suite, etc.)')
    ] = None
    city: Annotated[str, Field(description='City name')]
    state: Annotated[str, Field(description='State or province code')]
    country: Annotated[str, Field(description='ISO 3166-1 alpha-2 country code')]
    postal_code: Annotated[str, Field(description='Postal or ZIP code')]


class Type(StrEnum):
    url = 'url'
    platform = 'platform'
    unknown = 'unknown'


class AffiliateAttributionSource(BaseModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    type: Annotated[Type, Field(description='The type of attribution source.')]
    url: Annotated[
        AnyUrl | None, Field(description="Canonical content URL when type is 'url'.")
    ] = None


class AffiliateAttributionMetadata(RootModel[dict[str, str | float | bool]]):
    root: dict[str, str | float | bool]


class Touchpoint(StrEnum):
    first = 'first'
    last = 'last'


class AffiliateAttribution1(BaseModel):
    provider: Annotated[
        str,
        Field(
            description="Identifier for the attribution provider / affiliate network namespace (e.g., 'impact.com')."
        ),
    ]
    token: Annotated[
        str,
        Field(
            description='Opaque provider-issued token for fraud-resistant validation. Treat as secret.'
        ),
    ]
    publisher_id: Annotated[
        str | None,
        Field(
            description='Provider-scoped affiliate/publisher identifier. Required if token is omitted.'
        ),
    ] = None
    campaign_id: Annotated[
        str | None, Field(description='Provider-scoped campaign identifier.')
    ] = None
    creative_id: Annotated[
        str | None, Field(description='Provider-scoped creative identifier.')
    ] = None
    sub_id: Annotated[
        str | None, Field(description='Provider-scoped sub-tracking identifier.')
    ] = None
    source: AffiliateAttributionSource | None = None
    issued_at: Annotated[
        AwareDatetime | None,
        Field(description='RFC3339 timestamp when the attribution token was issued.'),
    ] = None
    expires_at: Annotated[
        AwareDatetime | None,
        Field(description='RFC3339 timestamp when the attribution token expires.'),
    ] = None
    metadata: AffiliateAttributionMetadata | None = None
    touchpoint: Annotated[
        Touchpoint | None,
        Field(
            description="Attribution touchpoint type. Use 'first' when capturing at session creation,\n'last' when capturing at completion. Enables multi-touch attribution models.\n"
        ),
    ] = None


class AffiliateAttribution2(BaseModel):
    provider: Annotated[
        str,
        Field(
            description="Identifier for the attribution provider / affiliate network namespace (e.g., 'impact.com')."
        ),
    ]
    token: Annotated[
        str | None,
        Field(
            description='Opaque provider-issued token for fraud-resistant validation. Treat as secret.'
        ),
    ] = None
    publisher_id: Annotated[
        str,
        Field(
            description='Provider-scoped affiliate/publisher identifier. Required if token is omitted.'
        ),
    ]
    campaign_id: Annotated[
        str | None, Field(description='Provider-scoped campaign identifier.')
    ] = None
    creative_id: Annotated[
        str | None, Field(description='Provider-scoped creative identifier.')
    ] = None
    sub_id: Annotated[
        str | None, Field(description='Provider-scoped sub-tracking identifier.')
    ] = None
    source: AffiliateAttributionSource | None = None
    issued_at: Annotated[
        AwareDatetime | None,
        Field(description='RFC3339 timestamp when the attribution token was issued.'),
    ] = None
    expires_at: Annotated[
        AwareDatetime | None,
        Field(description='RFC3339 timestamp when the attribution token expires.'),
    ] = None
    metadata: AffiliateAttributionMetadata | None = None
    touchpoint: Annotated[
        Touchpoint | None,
        Field(
            description="Attribution touchpoint type. Use 'first' when capturing at session creation,\n'last' when capturing at completion. Enables multi-touch attribution models.\n"
        ),
    ] = None


class AffiliateAttribution(RootModel[AffiliateAttribution1 | AffiliateAttribution2]):
    root: Annotated[
        AffiliateAttribution1 | AffiliateAttribution2,
        Field(
            description='Optional affiliate attribution data for crediting third-party publishers.\nWrite-only: not returned in responses. See RFC: Affiliate Attribution.\n\nForward compatibility: Servers SHOULD ignore unknown fields to support future extensions (per RFC §8.2).\n',
            examples=[
                {
                    'provider': 'impact.com',
                    'token': 'atp_01J8Z3WXYZ9ABC',
                    'publisher_id': 'pub_123',
                    'campaign_id': 'camp_summer2026',
                    'touchpoint': 'first',
                    'source': {
                        'type': 'url',
                        'url': 'https://example.com/product-review',
                    },
                    'issued_at': '2026-02-11T10:00:00Z',
                    'expires_at': '2026-02-11T11:00:00Z',
                }
            ],
        ),
    ]


class FulfillmentDetails(BaseModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    name: Annotated[
        str | None, Field(description='Full name for fulfillment contact')
    ] = None
    phone_number: Annotated[str | None, Field(description='Contact phone number')] = (
        None
    )
    email: Annotated[EmailStr | None, Field(description='Contact email address')] = None
    address: Annotated[Address | None, Field(description='Fulfillment address')] = None


class CompanyInfo(BaseModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    name: Annotated[str, Field(description='Company or organization name')]
    tax_id: Annotated[
        str | None, Field(description='Business tax identification number')
    ] = None
    department: Annotated[
        str | None, Field(description='Department within the organization')
    ] = None
    cost_center: Annotated[
        str | None, Field(description='Cost center code for internal accounting')
    ] = None


class LoyaltyInfo(BaseModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    tier: Annotated[str | None, Field(description='Loyalty program tier level')] = None
    points_balance: Annotated[
        int | None, Field(description='Current loyalty points balance')
    ] = None
    member_since: Annotated[
        AwareDatetime | None,
        Field(
            description='RFC 3339 timestamp when the customer joined the loyalty program'
        ),
    ] = None


class CertificateType(StrEnum):
    resale = 'resale'
    exempt_organization = 'exempt_organization'
    government = 'government'


class TaxExemption(BaseModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    certificate_id: Annotated[
        str, Field(description='Unique identifier for the tax exemption certificate')
    ]
    certificate_type: Annotated[
        CertificateType, Field(description='Type of tax exemption certificate')
    ]
    exempt_regions: Annotated[
        list[str] | None,
        Field(
            description='List of regions where the exemption applies (e.g., state codes)'
        ),
    ] = None
    expires_at: Annotated[
        AwareDatetime | None,
        Field(description='RFC 3339 timestamp when the exemption certificate expires'),
    ] = None


class AccountType(StrEnum):
    guest = 'guest'
    registered = 'registered'
    business = 'business'


class AuthenticationStatus(StrEnum):
    authenticated = 'authenticated'
    guest = 'guest'
    requires_signin = 'requires_signin'


class Buyer(BaseModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    first_name: Annotated[str | None, Field(description="Buyer's first name")] = None
    last_name: Annotated[str | None, Field(description="Buyer's last name")] = None
    full_name: Annotated[str | None, Field(description="Buyer's full name")] = None
    email: Annotated[EmailStr, Field(description="Buyer's email address")]
    phone_number: Annotated[str | None, Field(description="Buyer's phone number")] = (
        None
    )
    customer_id: Annotated[
        str | None, Field(description="Merchant's internal customer identifier")
    ] = None
    account_type: Annotated[
        AccountType | None, Field(description='Type of buyer account')
    ] = None
    authentication_status: Annotated[
        AuthenticationStatus | None, Field(description="Buyer's authentication status")
    ] = None
    company: CompanyInfo | None = None
    loyalty: LoyaltyInfo | None = None
    tax_exemption: TaxExemption | None = None


class SupportedEnum(StrEnum):
    field_3ds = '3ds'
    biometric = 'biometric'
    address_verification = 'address_verification'


class RequiredEnum(StrEnum):
    field_3ds = '3ds'
    biometric = 'biometric'


class Enforcement(StrEnum):
    always = 'always'
    conditional = 'conditional'
    optional = 'optional'


class DisplayContext(StrEnum):
    native = 'native'
    webview = 'webview'
    modal = 'modal'
    redirect = 'redirect'


class RedirectContext(StrEnum):
    in_app = 'in_app'
    external_browser = 'external_browser'
    none = 'none'


class InterventionCapabilities(BaseModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    supported: Annotated[
        list[SupportedEnum] | None,
        Field(
            description='Intervention types supported.\n- Agent request: Interventions the agent can handle\n- Seller response: Intersection of supported interventions\n'
        ),
    ] = None
    required: Annotated[
        list[RequiredEnum] | None,
        Field(
            description='Intervention methods required for this session (seller only).'
        ),
    ] = None
    enforcement: Annotated[
        Enforcement | None,
        Field(description='When required interventions are enforced (seller only).'),
    ] = None
    display_context: Annotated[
        DisplayContext | None,
        Field(description='How the Agent presents interventions (agent only).'),
    ] = None
    redirect_context: Annotated[
        RedirectContext | None,
        Field(description='How the Agent handles redirects (agent only).'),
    ] = None
    max_redirects: Annotated[
        int | None,
        Field(
            description='Maximum number of redirects the Agent can handle (agent only).',
            ge=0,
        ),
    ] = None
    max_interaction_depth: Annotated[
        int | None,
        Field(
            description='Maximum depth of nested interactions the Agent can handle (agent only).',
            ge=1,
        ),
    ] = None


class Extensions(RootModel[list[str]]):
    root: Annotated[
        list[str],
        Field(
            description="Extensions the agent understands (request). Simple identifiers like 'discount'."
        ),
    ]


class Extend(RootModel[str]):
    root: Annotated[
        str,
        Field(
            description='JSONPath expression identifying a schema field added by this extension',
            pattern='^\\$\\.[A-Za-z][A-Za-z0-9]*(\\.[A-Za-z][A-Za-z0-9_]*)*$',
        ),
    ]


class ExtensionDeclaration(BaseModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    name: Annotated[
        str,
        Field(
            description='Unique identifier for the extension.',
            pattern='^[a-z][a-z0-9_-]*(@\\d{4}-\\d{2}-\\d{2})?$|^[a-z][a-z0-9]*(?:\\.[a-z][a-z0-9_-]*)+(@\\d{4}-\\d{2}-\\d{2})?$',
        ),
    ]
    extends: Annotated[
        list[Extend] | None,
        Field(
            description='JSONPath expressions identifying the schema fields added by this extension.\nFormat: $.<SchemaName>.<fieldName> (e.g., $.CheckoutSession.discounts).\n'
        ),
    ] = None
    schema_: Annotated[
        AnyUrl | None,
        Field(
            alias='schema', description="URL to the extension's JSON Schema definition."
        ),
    ] = None
    spec: Annotated[
        AnyUrl | None,
        Field(description="URL to the extension's specification document."),
    ] = None


class Brand(StrEnum):
    visa = 'visa'
    mastercard = 'mastercard'
    amex = 'amex'
    discover = 'discover'
    diners = 'diners'
    jcb = 'jcb'
    unionpay = 'unionpay'
    eftpos = 'eftpos'
    interac = 'interac'


class FundingType(StrEnum):
    credit = 'credit'
    debit = 'debit'
    prepaid = 'prepaid'


class PaymentMethodObject(BaseModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    method: Annotated[str, Field(description='The payment method identifier')]
    brands: Annotated[
        list[Brand] | None, Field(description='Specific card brands/networks accepted')
    ] = None
    funding_types: Annotated[
        list[FundingType] | None,
        Field(description='For card methods, funding types accepted'),
    ] = None
    providers: Annotated[
        list[str] | None, Field(description='Optional PSP routing information')
    ] = None


class Item(BaseModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    id: Annotated[str, Field(description='Unique identifier for the item')]
    name: Annotated[str | None, Field(description='Display name of the item')] = None
    unit_amount: Annotated[
        int | None,
        Field(
            description='Price per unit in minor currency units (e.g. 100 cents for $1.00 or 100 for ¥100)'
        ),
    ] = None


class Type1(StrEnum):
    disclaimer = 'disclaimer'


class ContentType(StrEnum):
    plain = 'plain'
    markdown = 'markdown'


class Disclosure(BaseModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    type: Annotated[Type1, Field(description='Type of disclosure')]
    content_type: Annotated[
        ContentType,
        Field(
            description="Format of the disclosure content. When set to 'markdown', content MUST conform to CommonMark (https://spec.commonmark.org/0.31.2/). Raw HTML elements MUST NOT be included. When set to 'plain', content is plain text with no formatting."
        ),
    ]
    content: Annotated[
        str,
        Field(
            description="The disclosure text content. When content_type is 'markdown', this MUST be valid CommonMark with no raw HTML. Agents MUST render using a CommonMark-compliant parser with raw HTML output disabled or sanitized."
        ),
    ]


class CustomAttribute(BaseModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    display_name: Annotated[
        str, Field(description='Human-readable label for the attribute')
    ]
    value: Annotated[str, Field(description='Attribute value')]


class MarketplaceSellerDetails(BaseModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    name: Annotated[str, Field(description='Name of the marketplace seller or vendor')]


class PaymentHandler(BaseModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    id: Annotated[str, Field(description='Seller-defined handler identifier')]
    name: Annotated[
        str,
        Field(
            description='Handler name in reverse-DNS format (e.g., dev.acp.tokenized.card)'
        ),
    ]
    display_name: Annotated[
        str | None,
        Field(
            description='Human-readable name for UI (e.g., Credit Card). Use when showing payment options to the buyer.'
        ),
    ] = None
    version: Annotated[
        str,
        Field(
            description='Handler version in YYYY-MM-DD format',
            pattern='^\\d{4}-\\d{2}-\\d{2}$',
        ),
    ]
    spec: Annotated[AnyUrl, Field(description='URL to handler specification')]
    requires_delegate_payment: Annotated[
        bool,
        Field(description='Whether this handler requires using delegate_payment API'),
    ]
    requires_pci_compliance: Annotated[
        bool, Field(description='Whether this handler routes PCI DSS sensitive data')
    ]
    psp: Annotated[str, Field(description='Payment Service Provider identifier')]
    config_schema: Annotated[
        AnyUrl, Field(description='URL to JSON Schema for handler configuration')
    ]
    instrument_schemas: Annotated[
        list[AnyUrl], Field(description='URLs to JSON Schemas for payment instruments')
    ]
    config: Annotated[
        dict[str, Any], Field(description='Handler-specific configuration')
    ]


class Payment(BaseModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    handlers: Annotated[
        list[PaymentHandler], Field(description='Available payment handlers')
    ]


class VariantOption(BaseModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    name: Annotated[
        str, Field(description="Variant attribute name (e.g., 'Size', 'Color')")
    ]
    value: Annotated[
        str, Field(description="Variant attribute value (e.g., 'Large', 'Blue')")
    ]


class Unit(StrEnum):
    g = 'g'
    kg = 'kg'
    oz = 'oz'
    lb = 'lb'


class WeightInfo(BaseModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    value: Annotated[float, Field(description='Numeric weight value')]
    unit: Annotated[Unit, Field(description='Unit of measurement for weight')]


class Unit1(StrEnum):
    cm = 'cm'
    in_ = 'in'


class DimensionsInfo(BaseModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    length: Annotated[float, Field(description='Length dimension')]
    width: Annotated[float, Field(description='Width dimension')]
    height: Annotated[float, Field(description='Height dimension')]
    unit: Annotated[Unit1, Field(description='Unit of measurement for dimensions')]


class Type2(StrEnum):
    percentage = 'percentage'
    fixed = 'fixed'
    bogo = 'bogo'
    volume = 'volume'


class Source(StrEnum):
    coupon = 'coupon'
    automatic = 'automatic'
    loyalty = 'loyalty'


class DiscountDetail(BaseModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    code: Annotated[str | None, Field(description='Discount code if applicable')] = None
    type: Annotated[Type2, Field(description='Type of discount')]
    amount: Annotated[
        int,
        Field(
            description='Discount amount in minor currency units (e.g. 100 cents for $1.00 or 100 for ¥100)'
        ),
    ]
    description: Annotated[
        str | None, Field(description='Human-readable discount description')
    ] = None
    source: Annotated[Source | None, Field(description='Source of the discount')] = None


class AvailabilityStatus(StrEnum):
    in_stock = 'in_stock'
    low_stock = 'low_stock'
    out_of_stock = 'out_of_stock'
    backorder = 'backorder'
    pre_order = 'pre_order'


class TaxBreakdownItem(BaseModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    jurisdiction: Annotated[
        str,
        Field(
            description="Tax jurisdiction name (e.g., 'California State Tax', 'City of San Francisco')"
        ),
    ]
    rate: Annotated[
        float, Field(description='Tax rate as a decimal (e.g., 0.0875 for 8.75%)')
    ]
    amount: Annotated[
        int,
        Field(
            description='Tax amount in minor currency units (e.g. 100 cents for $1.00 or 100 for ¥100)'
        ),
    ]


class Type3(StrEnum):
    items_base_amount = 'items_base_amount'
    items_discount = 'items_discount'
    subtotal = 'subtotal'
    discount = 'discount'
    fulfillment = 'fulfillment'
    tax = 'tax'
    fee = 'fee'
    gift_wrap = 'gift_wrap'
    tip = 'tip'
    store_credit = 'store_credit'
    total = 'total'
    amount_refunded = 'amount_refunded'


class Total(BaseModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    type: Annotated[Type3, Field(description='Type of total line item')]
    display_text: Annotated[
        str, Field(description='Localized display text for this total')
    ]
    amount: Annotated[
        int,
        Field(
            description='Amount in minor currency units (e.g. 100 cents for $1.00 or 100 for ¥100)'
        ),
    ]
    presentment_amount: Annotated[
        int | None,
        Field(
            description='Amount in presentment currency minor units if different from settlement currency'
        ),
    ] = None
    description: Annotated[
        str | None, Field(description='Additional descriptive text for this total')
    ] = None
    breakdown: Annotated[
        list[TaxBreakdownItem] | None,
        Field(description='Detailed breakdown for tax totals'),
    ] = None


class Location(BaseModel):
    name: Annotated[str, Field(description='Location name')]
    address: Address
    phone: Annotated[str | None, Field(description='Location phone number')] = None
    instructions: Annotated[
        str | None, Field(description='Special pickup instructions')
    ] = None


class PickupType(StrEnum):
    in_store = 'in_store'
    curbside = 'curbside'
    locker = 'locker'


class FulfillmentOptionPickup(BaseModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    type: Annotated[
        Literal['pickup'], Field(description='Fulfillment type discriminator')
    ]
    id: Annotated[
        str, Field(description='Unique identifier for this fulfillment option')
    ]
    title: Annotated[str, Field(description='Display title for this pickup option')]
    description: Annotated[
        str | None, Field(description='Additional details about this pickup option')
    ] = None
    location: Annotated[Location, Field(description='Pickup location details')]
    pickup_type: Annotated[
        PickupType | None, Field(description='Type of pickup method')
    ] = None
    ready_by: Annotated[
        AwareDatetime | None,
        Field(description='RFC 3339 timestamp when order will be ready for pickup'),
    ] = None
    pickup_by: Annotated[
        AwareDatetime | None,
        Field(description='RFC 3339 timestamp by which order must be picked up'),
    ] = None
    totals: Annotated[
        list[Total], Field(description='Cost breakdown for this fulfillment option')
    ]


class DeliveryWindow(BaseModel):
    start: Annotated[
        AwareDatetime, Field(description='RFC 3339 timestamp for delivery window start')
    ]
    end: Annotated[
        AwareDatetime, Field(description='RFC 3339 timestamp for delivery window end')
    ]


class ServiceArea(BaseModel):
    radius_miles: Annotated[
        float | None, Field(description='Delivery radius in miles')
    ] = None
    center_postal_code: Annotated[
        str | None, Field(description='Center point postal code for delivery radius')
    ] = None


class FulfillmentOptionLocalDelivery(BaseModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    type: Annotated[
        Literal['local_delivery'], Field(description='Fulfillment type discriminator')
    ]
    id: Annotated[
        str, Field(description='Unique identifier for this fulfillment option')
    ]
    title: Annotated[
        str, Field(description='Display title for this local delivery option')
    ]
    description: Annotated[
        str | None, Field(description='Additional details about this delivery option')
    ] = None
    delivery_window: Annotated[
        DeliveryWindow | None, Field(description='Expected delivery time window')
    ] = None
    service_area: Annotated[
        ServiceArea | None,
        Field(description='Geographic service area for local delivery'),
    ] = None
    totals: Annotated[
        list[Total], Field(description='Cost breakdown for this fulfillment option')
    ]


class FulfillmentOptionShipping(BaseModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    type: Annotated[
        Literal['shipping'], Field(description='Fulfillment type discriminator')
    ]
    id: Annotated[
        str, Field(description='Unique identifier for this fulfillment option')
    ]
    title: Annotated[
        str,
        Field(
            description="Display title for this shipping option (e.g., 'Standard Shipping', 'Express')"
        ),
    ]
    description: Annotated[
        str | None, Field(description='Additional details about this shipping option')
    ] = None
    carrier: Annotated[
        str | None, Field(description="Shipping carrier name (e.g., 'USPS', 'FedEx')")
    ] = None
    earliest_delivery_time: Annotated[
        AwareDatetime | None,
        Field(description='RFC 3339 timestamp for earliest expected delivery'),
    ] = None
    latest_delivery_time: Annotated[
        AwareDatetime | None,
        Field(description='RFC 3339 timestamp for latest expected delivery'),
    ] = None
    totals: Annotated[
        list[Total], Field(description='Cost breakdown for this fulfillment option')
    ]


class FulfillmentOptionDigital(BaseModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    type: Annotated[
        Literal['digital'], Field(description='Fulfillment type discriminator')
    ]
    id: Annotated[
        str, Field(description='Unique identifier for this fulfillment option')
    ]
    title: Annotated[
        str, Field(description='Display title for this digital delivery option')
    ]
    description: Annotated[
        str | None,
        Field(description='Additional details about digital delivery method'),
    ] = None
    totals: Annotated[
        list[Total], Field(description='Cost breakdown for this fulfillment option')
    ]


class Type4(StrEnum):
    shipping = 'shipping'
    digital = 'digital'
    pickup = 'pickup'
    local_delivery = 'local_delivery'


class SelectedFulfillmentOption(BaseModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    type: Annotated[Type4, Field(description='Type of fulfillment option selected')]
    option_id: Annotated[
        str, Field(description='ID of the selected fulfillment option')
    ]
    item_ids: Annotated[
        list[str],
        Field(
            description='List of line item IDs associated with this fulfillment option'
        ),
    ]


class Severity(StrEnum):
    info = 'info'
    low = 'low'
    medium = 'medium'
    high = 'high'
    critical = 'critical'


class Resolution(StrEnum):
    recoverable = 'recoverable'
    requires_buyer_input = 'requires_buyer_input'
    requires_buyer_review = 'requires_buyer_review'


class MessageInfo(BaseModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    type: Annotated[Literal['info'], Field(description='Message type discriminator')]
    severity: Annotated[
        Severity | None,
        Field(description='Severity level of this informational message'),
    ] = None
    resolution: Annotated[
        Resolution | None,
        Field(
            description="Who resolves this message. 'recoverable': agent can fix via API. 'requires_buyer_input': buyer must provide info. 'requires_buyer_review': buyer must authorize."
        ),
    ] = None
    param: Annotated[str | None, Field(description='RFC 9535 JSONPath')] = None
    content_type: Annotated[
        ContentType,
        Field(
            description="Format of the message content. When set to 'markdown', content MUST conform to CommonMark (https://spec.commonmark.org/0.31.2/). Raw HTML elements MUST NOT be included. When set to 'plain', content is plain text with no formatting."
        ),
    ]
    content: Annotated[
        str,
        Field(
            description="Informational message text. When content_type is 'markdown', this MUST be valid CommonMark with no raw HTML. Agents MUST render using a CommonMark-compliant parser with raw HTML output disabled or sanitized."
        ),
    ]


class Code(StrEnum):
    low_stock = 'low_stock'
    high_demand = 'high_demand'
    shipping_delay = 'shipping_delay'
    price_change = 'price_change'
    expiring_promotion = 'expiring_promotion'
    limited_availability = 'limited_availability'
    discount_code_expired = 'discount_code_expired'
    discount_code_invalid = 'discount_code_invalid'
    discount_code_already_applied = 'discount_code_already_applied'
    discount_code_combination_disallowed = 'discount_code_combination_disallowed'
    discount_code_minimum_not_met = 'discount_code_minimum_not_met'
    discount_code_user_not_logged_in = 'discount_code_user_not_logged_in'
    discount_code_user_ineligible = 'discount_code_user_ineligible'
    discount_code_usage_limit_reached = 'discount_code_usage_limit_reached'


class MessageWarning(BaseModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    type: Annotated[Literal['warning'], Field(description='Message type discriminator')]
    code: Annotated[
        Code, Field(description='Warning code indicating the type of warning')
    ]
    severity: Annotated[
        Severity | None, Field(description='Severity level of this warning')
    ] = None
    resolution: Annotated[
        Resolution | None,
        Field(
            description="Who resolves this message. 'recoverable': agent can fix via API. 'requires_buyer_input': buyer must provide info. 'requires_buyer_review': buyer must authorize."
        ),
    ] = None
    param: Annotated[str | None, Field(description='RFC 9535 JSONPath')] = None
    content_type: Annotated[
        ContentType,
        Field(
            description="Format of the warning message content. When set to 'markdown', content MUST conform to CommonMark (https://spec.commonmark.org/0.31.2/). Raw HTML elements MUST NOT be included. When set to 'plain', content is plain text with no formatting."
        ),
    ]
    content: Annotated[
        str,
        Field(
            description="Warning message text. When content_type is 'markdown', this MUST be valid CommonMark with no raw HTML. Agents MUST render using a CommonMark-compliant parser with raw HTML output disabled or sanitized."
        ),
    ]


class Code1(StrEnum):
    missing = 'missing'
    invalid = 'invalid'
    out_of_stock = 'out_of_stock'
    payment_declined = 'payment_declined'
    requires_sign_in = 'requires_sign_in'
    requires_3ds = 'requires_3ds'
    low_stock = 'low_stock'
    quantity_exceeded = 'quantity_exceeded'
    coupon_invalid = 'coupon_invalid'
    coupon_expired = 'coupon_expired'
    minimum_not_met = 'minimum_not_met'
    maximum_exceeded = 'maximum_exceeded'
    region_restricted = 'region_restricted'
    age_verification_required = 'age_verification_required'
    approval_required = 'approval_required'
    unsupported = 'unsupported'
    not_found = 'not_found'
    conflict = 'conflict'
    rate_limited = 'rate_limited'
    expired = 'expired'
    intervention_required = 'intervention_required'


class MessageError(BaseModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    type: Annotated[Literal['error'], Field(description='Message type discriminator')]
    code: Annotated[Code1, Field(description='Error code indicating the type of error')]
    severity: Annotated[
        Severity | None, Field(description='Severity level of this error')
    ] = None
    resolution: Annotated[
        Resolution | None,
        Field(
            description="Who resolves this message. 'recoverable': agent can fix via API. 'requires_buyer_input': buyer must provide info. 'requires_buyer_review': buyer must authorize."
        ),
    ] = None
    param: Annotated[str | None, Field(description='RFC 9535 JSONPath')] = None
    content_type: Annotated[
        ContentType,
        Field(
            description="Format of the error message content. When set to 'markdown', content MUST conform to CommonMark (https://spec.commonmark.org/0.31.2/). Raw HTML elements MUST NOT be included. When set to 'plain', content is plain text with no formatting."
        ),
    ]
    content: Annotated[
        str,
        Field(
            description="Error message text. When content_type is 'markdown', this MUST be valid CommonMark with no raw HTML. Agents MUST render using a CommonMark-compliant parser with raw HTML output disabled or sanitized."
        ),
    ]


class Style(StrEnum):
    birthday = 'birthday'
    holiday = 'holiday'
    elegant = 'elegant'


class GiftWrap(BaseModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    enabled: Annotated[
        bool, Field(description='Whether gift wrapping is enabled for this order')
    ]
    style: Annotated[Style | None, Field(description='Gift wrap style selected')] = None
    charge: Annotated[
        int | None,
        Field(
            description='Additional charge for gift wrapping in minor currency units (e.g. 100 cents for $1.00 or 100 for ¥100)'
        ),
    ] = None


class Type5(StrEnum):
    terms_of_use = 'terms_of_use'
    privacy_policy = 'privacy_policy'
    return_policy = 'return_policy'
    shipping_policy = 'shipping_policy'
    contact_us = 'contact_us'
    about_us = 'about_us'
    faq = 'faq'
    support = 'support'


class Link(BaseModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    type: Annotated[Type5, Field(description='Type of link')]
    title: Annotated[str | None, Field(description='Display text for the link')] = None
    url: Annotated[AnyUrl, Field(description='URL destination')]


class SplitPayment(BaseModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    amount: Annotated[
        int,
        Field(
            description='Payment amount in minor currency units (e.g. 100 cents for $1.00 or 100 for ¥100) for this split'
        ),
    ]


class Credential(BaseModel):
    type: Annotated[str, Field(description='Credential type (e.g., spt, wallet_token)')]
    token: Annotated[str, Field(description='Credential token value')]


class Instrument(BaseModel):
    type: Annotated[
        str, Field(description='Instrument type (e.g., card, wallet_token)')
    ]
    credential: Annotated[Credential, Field(description='Payment credential')]


class PaymentTerms(StrEnum):
    immediate = 'immediate'
    net_15 = 'net_15'
    net_30 = 'net_30'
    net_60 = 'net_60'
    net_90 = 'net_90'


class PaymentData1(BaseModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    handler_id: Annotated[str, Field(description='ID of the payment handler to use')]
    instrument: Annotated[Instrument, Field(description='Payment instrument details')]
    billing_address: Address | None = None
    purchase_order_number: Annotated[
        str | None, Field(description='Purchase order number')
    ] = None
    payment_terms: Annotated[
        PaymentTerms | None, Field(description='Payment terms for B2B transactions')
    ] = None
    due_date: Annotated[
        AwareDatetime | None,
        Field(description='RFC 3339 timestamp when payment is due'),
    ] = None
    approval_required: Annotated[
        bool | None, Field(description='Whether this payment requires approval')
    ] = None


class Instrument1(BaseModel):
    type: Annotated[
        str, Field(description='Instrument type (e.g., card, wallet_token)')
    ]
    credential: Annotated[Credential, Field(description='Payment credential')]


class PaymentData2(BaseModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    handler_id: Annotated[
        str | None, Field(description='ID of the payment handler to use')
    ] = None
    instrument: Annotated[
        Instrument1 | None, Field(description='Payment instrument details')
    ] = None
    billing_address: Address | None = None
    purchase_order_number: Annotated[str, Field(description='Purchase order number')]
    payment_terms: Annotated[
        PaymentTerms | None, Field(description='Payment terms for B2B transactions')
    ] = None
    due_date: Annotated[
        AwareDatetime | None,
        Field(description='RFC 3339 timestamp when payment is due'),
    ] = None
    approval_required: Annotated[
        bool | None, Field(description='Whether this payment requires approval')
    ] = None


class PaymentData(RootModel[PaymentData1 | PaymentData2]):
    root: Annotated[
        PaymentData1 | PaymentData2,
        Field(
            description='Payment instrument data collected from the buyer (e.g., card details, wallet tokens)',
            examples=[{'type': 'vault_token', 'token': 'vt_01J8Z3WXYZ9ABC123'}],
        ),
    ]


class DestinationType(StrEnum):
    shipping = 'shipping'
    pickup = 'pickup'
    local_delivery = 'local_delivery'
    digital = 'digital'


class FulfillmentGroup(BaseModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    id: Annotated[
        str, Field(description='Unique identifier for this fulfillment group')
    ]
    item_ids: Annotated[
        list[str], Field(description='List of line item IDs in this fulfillment group')
    ]
    destination_type: Annotated[
        DestinationType, Field(description='Type of fulfillment for this group')
    ]
    fulfillment_details: FulfillmentDetails | None = None
    location_id: Annotated[
        str | None,
        Field(description='Location identifier for pickup or local delivery'),
    ] = None
    instructions: Annotated[
        str | None, Field(description='Special fulfillment instructions')
    ] = None


class EstimatedDelivery(BaseModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    earliest: Annotated[
        AwareDatetime,
        Field(description='RFC 3339 timestamp for earliest expected delivery'),
    ]
    latest: Annotated[
        AwareDatetime,
        Field(description='RFC 3339 timestamp for latest expected delivery'),
    ]


class OrderConfirmation(BaseModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    confirmation_number: Annotated[
        str | None, Field(description='Order confirmation number')
    ] = None
    confirmation_email_sent: Annotated[
        bool | None, Field(description='Whether a confirmation email has been sent')
    ] = None
    receipt_url: Annotated[
        AnyUrl | None, Field(description='URL to the order receipt')
    ] = None
    invoice_number: Annotated[
        str | None, Field(description='Invoice number if generated')
    ] = None


class SupportInfo(BaseModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    email: Annotated[EmailStr | None, Field(description='Support contact email')] = None
    phone: Annotated[str | None, Field(description='Support contact phone number')] = (
        None
    )
    hours: Annotated[str | None, Field(description='Support hours of operation')] = None
    help_center_url: Annotated[
        AnyUrl | None, Field(description="URL to merchant's help center")
    ] = None


class OrderLineItemQuantity(BaseModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    ordered: Annotated[
        int, Field(description='Quantity originally ordered by the customer', ge=1)
    ]
    current: Annotated[
        int,
        Field(
            description='Current active quantity on the order. May be less than ordered due to cancellations or returns. A value of 0 means the line item has been fully removed.',
            ge=0,
        ),
    ]
    fulfilled: Annotated[
        int | None,
        Field(
            description='Quantity that has been fulfilled (shipped, picked up, or digitally delivered). Applies to all fulfillment types, not just shipping.',
            ge=0,
        ),
    ] = 0


class LineItemReference(BaseModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    id: Annotated[str, Field(description='Line item ID reference')]
    quantity: Annotated[
        int, Field(description='Quantity in this fulfillment or adjustment', ge=1)
    ]


class Type6(StrEnum):
    shipping = 'shipping'
    pickup = 'pickup'
    digital = 'digital'


class DigitalDelivery(BaseModel):
    access_url: Annotated[
        AnyUrl | None,
        Field(
            description='URL to access digital content (download link, streaming page, etc.)'
        ),
    ] = None
    license_key: Annotated[
        str | None, Field(description='License or activation key')
    ] = None
    expires_at: Annotated[
        AwareDatetime | None,
        Field(description='When access expires (RFC 3339 timestamp)'),
    ] = None


class FulfillmentEvent(BaseModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    id: Annotated[str, Field(description='Event identifier')]
    type: Annotated[
        str,
        Field(
            description="Event type. Implementations MUST accept unrecognized values gracefully. Defined values: 'processing', 'shipped', 'in_transit', 'out_for_delivery', 'ready_for_pickup', 'delivered', 'failed_attempt', 'returned_to_sender', 'canceled', 'undeliverable'. 'out_for_delivery' and 'ready_for_pickup' are ACP extensions for richer agent experiences."
        ),
    ]
    occurred_at: Annotated[
        AwareDatetime, Field(description='RFC 3339 timestamp when this event occurred')
    ]
    description: Annotated[
        str | None,
        Field(description="Human-readable description (e.g., 'Left at front door')"),
    ] = None
    location: Annotated[
        str | None,
        Field(description="Location where this event occurred (e.g., 'Memphis, TN')"),
    ] = None


class Adjustment(BaseModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    id: Annotated[str, Field(description='Adjustment identifier')]
    type: Annotated[
        str,
        Field(
            description="Type of adjustment. Implementations MUST accept unrecognized values gracefully. Defined values: 'refund', 'credit', 'return', 'exchange', 'price_adjustment', 'cancellation', 'dispute'. Use 'refund' for both full and partial refunds (distinguish by amount). 'credit' replaces 'store_credit'. 'dispute' covers chargebacks."
        ),
    ]
    occurred_at: Annotated[
        AwareDatetime,
        Field(description='RFC 3339 timestamp when this adjustment occurred'),
    ]
    status: Annotated[
        str,
        Field(
            description="Adjustment status. Implementations MUST accept unrecognized values gracefully. Defined values: 'pending', 'completed', 'failed'."
        ),
    ]
    line_items: Annotated[
        list[LineItemReference] | None,
        Field(
            description='Which line items and quantities are affected (optional for order-level adjustments)'
        ),
    ] = None
    amount: Annotated[
        int | None,
        Field(
            description='Total amount credited to the buyer in minor currency units, inclusive of any applicable tax'
        ),
    ] = None
    currency: Annotated[
        str | None, Field(description='ISO 4217 currency code', pattern='^[a-z]{3}$')
    ] = None
    description: Annotated[
        str | None, Field(description="Human-readable reason (e.g., 'Defective item')")
    ] = None
    reason: Annotated[str | None, Field(description='Structured reason code')] = None


class ProtocolVersion(BaseModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    version: Annotated[
        str,
        Field(
            description='ACP protocol version in YYYY-MM-DD format.',
            examples=['2026-01-27'],
            pattern='^\\d{4}-\\d{2}-\\d{2}$',
        ),
    ]


class DiscountAllocation(BaseModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    path: Annotated[
        str,
        Field(
            description="JSONPath to the allocation target (e.g., '$.line_items[0]', '$.totals.shipping')."
        ),
    ]
    amount: Annotated[
        int,
        Field(
            description='Amount allocated to this target in minor (cents) currency units.',
            ge=0,
        ),
    ]


class Duration(StrEnum):
    once = 'once'
    repeating = 'repeating'
    forever = 'forever'


class Coupon(BaseModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    id: Annotated[str, Field(description='Unique identifier for the coupon.')]
    name: Annotated[
        str,
        Field(description="Human-readable coupon name (e.g., 'Summer Sale 20% Off')."),
    ]
    percent_off: Annotated[
        float | None,
        Field(
            description='Percentage discount (0-100). Mutually exclusive with amount_off.',
            ge=0.0,
            le=100.0,
        ),
    ] = None
    amount_off: Annotated[
        int | None,
        Field(
            description='Fixed discount amount in minor currency units. Mutually exclusive with percent_off.',
            ge=0,
        ),
    ] = None
    currency: Annotated[
        str | None,
        Field(
            description='ISO 4217 currency code for amount_off. Required if amount_off is set.',
            pattern='^[a-z]{3}$',
        ),
    ] = None
    duration: Annotated[
        Duration | None,
        Field(
            description="How long the discount applies. 'once' = single use, 'repeating' = multiple billing periods, 'forever' = indefinitely."
        ),
    ] = None
    duration_in_months: Annotated[
        int | None,
        Field(
            description="Number of months the coupon applies if duration is 'repeating'.",
            ge=1,
        ),
    ] = None
    max_redemptions: Annotated[
        int | None,
        Field(
            description='Maximum number of times this coupon can be redeemed across all customers.',
            ge=1,
        ),
    ] = None
    times_redeemed: Annotated[
        int | None,
        Field(description='Number of times this coupon has been redeemed.', ge=0),
    ] = None
    metadata: Annotated[
        dict[str, str] | None,
        Field(description='Arbitrary key-value metadata attached to the coupon.'),
    ] = None


class Method(StrEnum):
    each = 'each'
    across = 'across'


class AppliedDiscount(BaseModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    id: Annotated[
        str, Field(description='Unique identifier for this applied discount instance.')
    ]
    code: Annotated[
        str | None,
        Field(
            description='The discount code entered by the user. Omitted for automatic discounts.'
        ),
    ] = None
    coupon: Coupon
    amount: Annotated[
        int,
        Field(
            description='Total discount amount in minor (cents) currency units.', ge=0
        ),
    ]
    automatic: Annotated[
        bool | None,
        Field(
            description='True if applied automatically by merchant rules (no code required).'
        ),
    ] = False
    start: Annotated[
        AwareDatetime | None,
        Field(description='RFC 3339 timestamp when the discount became active.'),
    ] = None
    end: Annotated[
        AwareDatetime | None,
        Field(description='RFC 3339 timestamp when the discount expires.'),
    ] = None
    method: Annotated[
        Method | None,
        Field(
            description="Allocation method. 'each' = applied independently per item. 'across' = split proportionally by value."
        ),
    ] = None
    priority: Annotated[
        int | None,
        Field(
            description='Stacking order for discount calculation. Lower numbers applied first (1 = first).',
            ge=1,
        ),
    ] = None
    allocations: Annotated[
        list[DiscountAllocation] | None,
        Field(
            description='Breakdown of where this discount was allocated. Sum of allocation amounts equals total amount.'
        ),
    ] = None


class DiscountErrorCode(StrEnum):
    discount_code_expired = 'discount_code_expired'
    discount_code_invalid = 'discount_code_invalid'
    discount_code_already_applied = 'discount_code_already_applied'
    discount_code_combination_disallowed = 'discount_code_combination_disallowed'
    discount_code_minimum_not_met = 'discount_code_minimum_not_met'
    discount_code_user_not_logged_in = 'discount_code_user_not_logged_in'
    discount_code_user_ineligible = 'discount_code_user_ineligible'
    discount_code_usage_limit_reached = 'discount_code_usage_limit_reached'


class DiscountsRequest(BaseModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    codes: Annotated[
        list[str] | None,
        Field(
            description='Discount codes to apply. Case-insensitive. Replaces previously submitted codes. Send empty array to clear.'
        ),
    ] = None


class PaymentResponse(BaseModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    provider: Annotated[
        str | None, Field(description='Payment provider identifier')
    ] = None
    instruments: Annotated[
        list[dict[str, Any]] | None, Field(description='Available payment instruments')
    ] = None
    handlers: Annotated[
        list[dict[str, Any]] | None, Field(description='Available payment handlers')
    ] = None


class MarketingConsentOption(BaseModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    channel: Annotated[
        str,
        Field(
            description='Channel for marketing consent.',
            examples=['email', 'sms', 'whatsapp'],
        ),
    ]
    display_text: Annotated[
        str,
        Field(
            description="What the buyer is consenting to receive, e.g., 'promotional emails, product launches, and exclusive offers'. Agents MAY use this to compose their own consent prompt."
        ),
    ]
    privacy_policy_url: Annotated[
        AnyUrl,
        Field(
            description="URL to the seller's privacy policy governing use of the buyer's contact information for marketing."
        ),
    ]
    is_subscribed: Annotated[
        bool | None,
        Field(
            description='Whether the buyer is currently subscribed to marketing via this channel. When true, agents SHOULD render the consent checkbox as pre-checked. Defaults to false if omitted.'
        ),
    ] = None


class MarketingConsent(BaseModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    channel: Annotated[
        str,
        Field(
            description='Channel matching the consent option channel.',
            examples=['email', 'sms', 'whatsapp'],
        ),
    ]
    opted_in: Annotated[
        bool,
        Field(
            description='Whether the buyer consented to receive marketing via this channel.'
        ),
    ]


class Status(StrEnum):
    incomplete = 'incomplete'
    not_ready_for_payment = 'not_ready_for_payment'
    requires_escalation = 'requires_escalation'
    authentication_required = 'authentication_required'
    ready_for_payment = 'ready_for_payment'
    pending_approval = 'pending_approval'
    complete_in_progress = 'complete_in_progress'
    completed = 'completed'
    canceled = 'canceled'
    in_progress = 'in_progress'
    expired = 'expired'


class CheckoutSessionUpdateRequest(BaseModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    buyer: Buyer | None = None
    line_items: Annotated[
        list[Item] | None, Field(description='Items to update in the checkout session')
    ] = None
    fulfillment_details: FulfillmentDetails | None = None
    fulfillment_groups: Annotated[
        list[FulfillmentGroup] | None,
        Field(description='Updated fulfillment groupings'),
    ] = None
    selected_fulfillment_options: Annotated[
        list[SelectedFulfillmentOption] | None,
        Field(description='Fulfillment option selected by the buyer'),
    ] = None
    coupons: Annotated[
        list[str] | None,
        Field(
            description='DEPRECATED: Use discounts.codes instead. Discount codes to apply.'
        ),
    ] = None
    discounts: Annotated[
        DiscountsRequest | None,
        Field(
            description='Discount codes to apply. Replaces previously submitted codes.'
        ),
    ] = None


class RiskSignals(BaseModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    ip_address: Annotated[str | None, Field(description='IP address of the buyer')] = (
        None
    )
    user_agent: Annotated[
        str | None, Field(description="User agent string of the buyer's browser")
    ] = None
    accept_language: Annotated[
        str | None, Field(description="Accept-Language header from the buyer's browser")
    ] = None
    session_id: Annotated[
        str | None, Field(description='Session identifier for the buyer')
    ] = None
    device_fingerprint: Annotated[
        str | None, Field(description='Device fingerprint for fraud detection')
    ] = None


class AcquirerDetails(BaseModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    acquirer_bin: Annotated[
        str,
        Field(
            description='The Acquirer BIN (directory-server specific).', max_length=11
        ),
    ]
    acquirer_country: Annotated[
        str,
        Field(
            description='Two-letter ISO 3166-1 alpha-2 country code.',
            max_length=2,
            min_length=2,
        ),
    ]
    acquirer_merchant_id: Annotated[
        str,
        Field(description='The Merchant ID assigned by the acquirer.', max_length=35),
    ]
    merchant_name: Annotated[
        str, Field(description='Merchant name assigned by the acquirer.', max_length=40)
    ]
    requestor_id: Annotated[
        str | None,
        Field(
            description='Requestor ID (if required by the directory server).',
            max_length=35,
        ),
    ] = None


class DirectoryServer(StrEnum):
    american_express = 'american_express'
    mastercard = 'mastercard'
    visa = 'visa'


class Type7(StrEnum):
    challenge = 'challenge'
    frictionless = 'frictionless'


class Type8(StrEnum):
    mandated = 'mandated'
    preferred = 'preferred'


class Challenge(BaseModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    type: Annotated[
        Type8 | None, Field(description='Subtype of challenge preference.\n')
    ] = None


class Type9(StrEnum):
    low_risk = 'low_risk'


class Frictionless(BaseModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    type: Annotated[
        Type9 | None, Field(description='Subtype of frictionless preference.\n')
    ] = None


class FlowPreference(BaseModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    type: Annotated[
        Type7,
        Field(
            description='Type of flow requested for this 3DS Authentication. "challenge" requests a challenge flow; "frictionless" requests a frictionless flow.\n'
        ),
    ]
    challenge: Annotated[
        Challenge | None,
        Field(description='Details about the requested challenge flow.\n'),
    ] = None
    frictionless: Annotated[
        Frictionless | None,
        Field(description='Details about the requested frictionless flow.\n'),
    ] = None


class AuthenticationMetadata(BaseModel):
    model_config = ConfigDict(
        extra='allow',
    )
    acquirer_details: Annotated[
        AcquirerDetails,
        Field(
            description='Details about the acquirer used for this 3DS Authentication. This object MUST be present.'
        ),
    ]
    directory_server: Annotated[
        DirectoryServer,
        Field(description='The 3DS directory server used for this Authentication.'),
    ]
    flow_preference: Annotated[
        FlowPreference | None,
        Field(
            description="Contains additional details on the seller's preference for the 3DS authentication flow. Sellers MAY request a preference, but issuers ultimately decide the actual flow.\n"
        ),
    ] = None


class Outcome(StrEnum):
    abandoned = 'abandoned'
    attempt_acknowledged = 'attempt_acknowledged'
    authenticated = 'authenticated'
    canceled = 'canceled'
    denied = 'denied'
    informational = 'informational'
    internal_error = 'internal_error'
    not_supported = 'not_supported'
    processing_error = 'processing_error'
    rejected = 'rejected'


class ElectronicCommerceIndicator(StrEnum):
    field_01 = '01'
    field_02 = '02'
    field_05 = '05'
    field_06 = '06'
    field_07 = '07'


class OutcomeDetails(BaseModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    three_ds_cryptogram: Annotated[
        str,
        Field(
            description='The 3DS cryptogram (authentication value / AAV/CAVV/AEVV). This value is 20 bytes, base64-encoded into a 28-character string.\n',
            examples=['AbCdEfGhIjKlMnOpQrStUvWxY0='],
        ),
    ]
    electronic_commerce_indicator: Annotated[
        ElectronicCommerceIndicator,
        Field(
            description='Electronic Commerce Indicator (ECI) returned by the 3D Secure provider. Indicates the degree/type of authentication performed.\n',
            examples=['05'],
        ),
    ]
    transaction_id: Annotated[
        str,
        Field(
            description='Transaction identifier returned by the 3DS system: - For 3DS1: the XID - For 3DS2: the Directory Server Transaction ID (dsTransID)\n',
            examples=['dsTransId_abc123'],
        ),
    ]
    version: Annotated[
        str,
        Field(
            description='The 3D Secure version used for this authentication (for example "1.0.2" or "2.2.0").\n',
            examples=['2.2.0'],
        ),
    ]


class AuthenticationResult(BaseModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    outcome: Annotated[
        Outcome,
        Field(
            description='The outcome of this 3DS Authentication.',
            examples=['authenticated'],
        ),
    ]
    outcome_details: Annotated[
        OutcomeDetails | None,
        Field(
            description="Detailed authentication data. This field is required when the outcome is 'authenticated', 'informational', or 'attempt_acknowledged'.\n"
        ),
    ] = None


class ReasonCode(StrEnum):
    price_sensitivity = 'price_sensitivity'
    shipping_cost = 'shipping_cost'
    shipping_speed = 'shipping_speed'
    product_fit = 'product_fit'
    trust_security = 'trust_security'
    returns_policy = 'returns_policy'
    payment_options = 'payment_options'
    comparison = 'comparison'
    timing_deferred = 'timing_deferred'
    other = 'other'


class IntentTrace(BaseModel):
    reason_code: Annotated[
        ReasonCode,
        Field(
            description='Reason for abandonment. This enum is extensible: servers SHOULD accept\nunrecognized values and treat them as "other" (see RFC Section 7.2).\nValidators SHOULD be configured for lenient enum handling.\n'
        ),
    ]
    trace_summary: Annotated[
        str | None,
        Field(
            description='A generated summary of the specific objection or negotiation gap.',
            max_length=500,
        ),
    ] = None
    metadata: Annotated[
        dict[str, str | float | bool] | None,
        Field(description='Additional structured metadata about the intent'),
    ] = None


class CancelSessionRequest(BaseModel):
    intent_trace: IntentTrace | None = None


class Type10(StrEnum):
    invalid_request = 'invalid_request'
    processing_error = 'processing_error'
    service_unavailable = 'service_unavailable'


class Error(BaseModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    type: Annotated[
        Type10,
        Field(description='Error type indicating the category of protocol-level error'),
    ]
    code: Annotated[str, Field(description='Implementation-defined error code')]
    message: Annotated[str, Field(description='Human-readable error message')]
    param: Annotated[str | None, Field(description='RFC 9535 JSONPath (optional)')] = (
        None
    )


class Extensions1(RootModel[list[ExtensionDeclaration]]):
    root: Annotated[
        list[ExtensionDeclaration],
        Field(
            description='Active extensions for this session (response). Objects with name, extends, schema, spec.'
        ),
    ]


class Capabilities(BaseModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    payment: Payment | None = None
    interventions: InterventionCapabilities | None = None
    extensions: Annotated[
        Extensions | Extensions1 | None,
        Field(
            description='Extensions supported by the party.\nRequests: array of extension identifiers.\nResponses: array of extension declaration objects.\n'
        ),
    ] = None


class LineItem(BaseModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    id: Annotated[str, Field(description='Unique identifier for the line item')]
    item: Item
    quantity: Annotated[
        int, Field(description='Number of units for this line item', ge=1)
    ]
    name: Annotated[str | None, Field(description='Display name of the line item')] = (
        None
    )
    description: Annotated[
        str | None, Field(description='Detailed description of the line item')
    ] = None
    images: Annotated[
        list[AnyUrl] | None, Field(description='Array of image URLs for this line item')
    ] = None
    unit_amount: Annotated[
        int | None,
        Field(
            description='The unit price of the line item in the smallest currency unit (e.g., cents for USD)'
        ),
    ] = None
    disclosures: Annotated[
        list[Disclosure] | None,
        Field(description='Legal disclosures or disclaimers for this item'),
    ] = None
    custom_attributes: Annotated[
        list[CustomAttribute] | None,
        Field(description='Custom attributes specific to this line item'),
    ] = None
    marketplace_seller_details: MarketplaceSellerDetails | None = None
    product_id: Annotated[
        str | None, Field(description="Merchant's product identifier")
    ] = None
    sku: Annotated[str | None, Field(description='Stock keeping unit identifier')] = (
        None
    )
    variant_id: Annotated[
        str | None, Field(description='Product variant identifier')
    ] = None
    category: Annotated[str | None, Field(description='Product category')] = None
    tags: Annotated[list[str] | None, Field(description='Product tags or labels')] = (
        None
    )
    weight: WeightInfo | None = None
    dimensions: DimensionsInfo | None = None
    availability_status: Annotated[
        AvailabilityStatus | None,
        Field(description='Current availability status of the item'),
    ] = None
    available_quantity: Annotated[
        int | None, Field(description='Quantity currently available for purchase', ge=0)
    ] = None
    max_quantity_per_order: Annotated[
        int | None, Field(description='Maximum quantity allowed per order', ge=1)
    ] = None
    fulfillable_on: Annotated[
        AwareDatetime | None,
        Field(
            description='RFC 3339 timestamp when item becomes available for fulfillment'
        ),
    ] = None
    variant_options: Annotated[
        list[VariantOption] | None,
        Field(description='Selected product variant options (e.g., size, color)'),
    ] = None
    discount_details: Annotated[
        list[DiscountDetail] | None,
        Field(description='Line-item level discount details'),
    ] = None
    tax_exempt: Annotated[
        bool | None, Field(description='Whether this line item is tax exempt')
    ] = None
    tax_exemption_reason: Annotated[
        str | None, Field(description='Reason for tax exemption if applicable')
    ] = None
    parent_id: Annotated[
        str | None,
        Field(description='Reference to parent line item for bundled products'),
    ] = None
    totals: Annotated[
        list[Total],
        Field(
            description='Line-item level totals breakdown including base_amount, discount, subtotal, tax, and total'
        ),
    ]


class OrderLineItem(BaseModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    id: Annotated[
        str,
        Field(
            description='Line item identifier, used for references in fulfillments and adjustments'
        ),
    ]
    title: Annotated[str, Field(description='Product name')]
    product_id: Annotated[str | None, Field(description='Catalog product ID')] = None
    description: Annotated[str | None, Field(description='Product description')] = None
    image_url: Annotated[AnyUrl | None, Field(description='Product image URL')] = None
    url: Annotated[AnyUrl | None, Field(description='Product page URL')] = None
    quantity: OrderLineItemQuantity
    unit_price: Annotated[
        int | None, Field(description='Price per unit in minor currency units (cents)')
    ] = None
    subtotal: Annotated[
        int | None,
        Field(
            description='Line total in minor currency units (quantity.ordered * unit_price)'
        ),
    ] = None
    totals: Annotated[
        list[Total] | None,
        Field(
            description='Optional line-item level totals breakdown using the same Total schema as checkout. Merchants who can provide richer breakdowns MAY use this alongside or instead of unit_price/subtotal.'
        ),
    ] = None
    status: Annotated[
        str | None,
        Field(
            description="Derived from quantity fields. Implementations MUST accept unrecognized values gracefully. Defined values: 'processing', 'partial', 'fulfilled', 'removed'. Rules: 'removed' if current==0, 'fulfilled' if fulfilled==current, 'partial' if 0<fulfilled<current, 'processing' otherwise."
        ),
    ] = None


class Fulfillment(BaseModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    id: Annotated[str, Field(description='Fulfillment identifier')]
    type: Annotated[Type6, Field(description='Fulfillment method type')]
    status: Annotated[
        str | None,
        Field(
            description="Current fulfillment status. Implementations MUST accept unrecognized values gracefully. Defined values: 'pending', 'processing', 'shipped', 'in_transit', 'out_for_delivery', 'ready_for_pickup', 'delivered', 'failed', 'canceled'. Not all statuses apply to all types:\n- shipping: pending, processing, shipped, in_transit, out_for_delivery, delivered, failed, canceled\n- pickup: pending, processing, ready_for_pickup, delivered, failed, canceled\n- digital: pending, processing, delivered, failed, canceled\n"
        ),
    ] = None
    line_items: Annotated[
        list[LineItemReference] | None,
        Field(description='Which line items and quantities are in this fulfillment'),
    ] = None
    carrier: Annotated[
        str | None,
        Field(
            description="Carrier name (e.g., 'FedEx', 'UPS', 'USPS'). Applies to type: shipping."
        ),
    ] = None
    tracking_number: Annotated[
        str | None,
        Field(description='Carrier tracking number. Applies to type: shipping.'),
    ] = None
    tracking_url: Annotated[
        AnyUrl | None,
        Field(description='URL to track this shipment. Applies to type: shipping.'),
    ] = None
    destination: Address | None = None
    estimated_delivery: EstimatedDelivery | None = None
    digital_delivery: Annotated[
        DigitalDelivery | None,
        Field(description='Digital delivery details. Applies to type: digital.'),
    ] = None
    description: Annotated[
        str | None,
        Field(
            description="Human-readable description (e.g., 'Backordered - ships Feb 15')"
        ),
    ] = None
    events: Annotated[
        list[FulfillmentEvent] | None,
        Field(description='Append-only event log tracking fulfillment progress'),
    ] = None


class RejectedDiscount(BaseModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    code: Annotated[str, Field(description='The discount code that was rejected.')]
    reason: Annotated[
        DiscountErrorCode,
        Field(description='Error code indicating why the discount was rejected.'),
    ]
    message: Annotated[
        str | None,
        Field(description='Human-readable explanation of why the code was rejected.'),
    ] = None


class DiscountsResponse(BaseModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    codes: Annotated[
        list[str] | None, Field(description='Echo of submitted discount codes.')
    ] = None
    applied: Annotated[
        list[AppliedDiscount] | None,
        Field(description='Discounts successfully applied (code-based and automatic).'),
    ] = None
    rejected: Annotated[
        list[RejectedDiscount] | None,
        Field(description='Discount codes that could not be applied, with reasons.'),
    ] = None


class CheckoutSessionBase(BaseModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    id: Annotated[str, Field(description='Unique identifier for the checkout session')]
    protocol: ProtocolVersion | None = None
    capabilities: Capabilities
    buyer: Buyer | None = None
    status: Annotated[
        Status, Field(description='Current status of the checkout session')
    ]
    currency: Annotated[str, Field(description='ISO 4217 settlement currency code')]
    presentment_currency: Annotated[
        str | None,
        Field(
            description='ISO 4217 presentment currency code if different from settlement currency'
        ),
    ] = None
    exchange_rate: Annotated[
        float | None,
        Field(description='Exchange rate from presentment to settlement currency'),
    ] = None
    exchange_rate_timestamp: Annotated[
        AwareDatetime | None,
        Field(description='RFC 3339 timestamp when exchange rate was determined'),
    ] = None
    locale: Annotated[
        str | None,
        Field(description="Locale code (e.g., 'en-US') for localizing content"),
    ] = None
    timezone: Annotated[
        str | None,
        Field(description="IANA timezone identifier (e.g., 'America/New_York')"),
    ] = None
    line_items: Annotated[
        list[LineItem], Field(description='Line items in the checkout session')
    ]
    fulfillment_details: FulfillmentDetails | None = None
    fulfillment_options: Annotated[
        list[
            FulfillmentOptionShipping
            | FulfillmentOptionDigital
            | FulfillmentOptionPickup
            | FulfillmentOptionLocalDelivery
        ],
        Field(description='Available fulfillment options'),
    ]
    selected_fulfillment_options: Annotated[
        list[SelectedFulfillmentOption] | None,
        Field(description='Currently selected fulfillment options'),
    ] = None
    fulfillment_groups: Annotated[
        list[FulfillmentGroup] | None,
        Field(description='Optional grouping of line items by fulfillment method'),
    ] = None
    totals: Annotated[list[Total], Field(description='Cart-level totals breakdown')]
    messages: Annotated[
        list[MessageInfo | MessageWarning | MessageError],
        Field(
            description='Messages to communicate with the buyer (info, warnings, errors)'
        ),
    ]
    links: Annotated[
        list[Link], Field(description='Relevant links (terms, policies, support)')
    ]
    authentication_metadata: AuthenticationMetadata | None = None
    created_at: Annotated[
        AwareDatetime | None,
        Field(description='RFC 3339 timestamp when the session was created'),
    ] = None
    updated_at: Annotated[
        AwareDatetime | None, Field(description='RFC 3339 timestamp of last update')
    ] = None
    expires_at: Annotated[
        AwareDatetime | None,
        Field(description='RFC 3339 timestamp when the session expires'),
    ] = None
    continue_url: Annotated[
        AnyUrl | None,
        Field(description='URL to continue or resume the checkout session'),
    ] = None
    metadata: Annotated[
        dict[str, Any] | None, Field(description='Arbitrary metadata for merchant use')
    ] = None
    quote_id: Annotated[
        str | None,
        Field(description='Quote identifier if this session is based on a quote'),
    ] = None
    quote_expires_at: Annotated[
        AwareDatetime | None,
        Field(description='RFC 3339 timestamp when the quote expires'),
    ] = None
    marketing_consent_options: Annotated[
        list[MarketingConsentOption] | None,
        Field(
            description='Marketing consent options the seller offers. When present, the agent SHOULD display these to the buyer before checkout completion. Agents MAY selectively surface a subset of options; options not surfaced MUST be omitted from marketing_consents. When absent, the agent MUST NOT surface any marketing consent UI. An empty array is equivalent to absent.'
        ),
    ] = None
    discounts: Annotated[
        DiscountsResponse | None,
        Field(
            description="Discount extension: submitted codes and applied discounts. Present when the 'discount' extension is active."
        ),
    ] = None


class CheckoutSession(CheckoutSessionBase):
    pass


class CheckoutSessionCreateRequest(BaseModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    buyer: Buyer | None = None
    line_items: Annotated[
        list[Item],
        Field(description='Items to add to the checkout session', min_length=1),
    ]
    currency: Annotated[str, Field(description='ISO 4217 currency code')]
    fulfillment_details: FulfillmentDetails | None = None
    capabilities: Capabilities
    fulfillment_groups: Annotated[
        list[FulfillmentGroup] | None,
        Field(description='Grouping of items by fulfillment method'),
    ] = None
    affiliate_attribution: AffiliateAttribution | None = None
    coupons: Annotated[
        list[str] | None,
        Field(
            description='DEPRECATED: Use discounts.codes instead. Discount codes to apply.'
        ),
    ] = None
    discounts: Annotated[
        DiscountsRequest | None,
        Field(description='Discount codes to apply to the checkout session.'),
    ] = None
    locale: Annotated[
        str | None,
        Field(description="Locale code for localizing content (e.g., 'en-US')"),
    ] = None
    timezone: Annotated[
        str | None,
        Field(description="IANA timezone identifier (e.g., 'America/New_York')"),
    ] = None
    quote_id: Annotated[
        str | None,
        Field(description='Quote identifier if this session is based on a quote'),
    ] = None
    metadata: Annotated[
        dict[str, Any] | None, Field(description='Arbitrary metadata for merchant use')
    ] = None


class CheckoutSessionCompleteRequest(BaseModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    buyer: Buyer | None = None
    payment_data: PaymentData
    authentication_result: AuthenticationResult | None = None
    affiliate_attribution: AffiliateAttribution | None = None
    risk_signals: RiskSignals | None = None
    marketing_consents: Annotated[
        list[MarketingConsent] | None,
        Field(
            description="Buyer's marketing consent decisions. Agents SHOULD include an entry for each consent option surfaced to the buyer. Options not surfaced MUST be omitted -- omission preserves existing subscription state. Sellers SHOULD ignore entries in marketing_consents that do not correspond to a channel in marketing_consent_options."
        ),
    ] = None


class Order(BaseModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    type: Annotated[
        Literal['order'] | None,
        Field(
            description="Discriminator field for webhook payloads. Always 'order' when present."
        ),
    ] = None
    id: Annotated[str, Field(description='Unique identifier for the order')]
    checkout_session_id: Annotated[
        str, Field(description='ID of the checkout session that created this order')
    ]
    order_number: Annotated[
        str | None,
        Field(description='Human-readable order number for customer reference'),
    ] = None
    permalink_url: Annotated[
        AnyUrl,
        Field(description='Permanent URL where the customer can view order details'),
    ]
    status: Annotated[
        str | None,
        Field(
            description="Order-level status. Implementations MUST accept unrecognized values gracefully. Defined values: 'created', 'confirmed', 'manual_review', 'processing', 'shipped', 'completed', 'canceled'. 'completed' means all items have been delivered/received regardless of fulfillment method. Distinct from LineItem.status 'fulfilled', which indicates the seller has dispatched the item."
        ),
    ] = None
    estimated_delivery: EstimatedDelivery | None = None
    confirmation: OrderConfirmation | None = None
    support: SupportInfo | None = None
    line_items: Annotated[
        list[OrderLineItem] | None,
        Field(description='What was ordered, with per-item fulfillment tracking'),
    ] = None
    fulfillments: Annotated[
        list[Fulfillment] | None,
        Field(description='How items are being delivered (shipping, pickup, digital)'),
    ] = None
    adjustments: Annotated[
        list[Adjustment] | None,
        Field(description='Post-order changes: refunds, credits, returns, disputes'),
    ] = None
    totals: Annotated[
        list[Total] | None,
        Field(
            description="Order-level totals using the same Total schema as checkout. The 'total' entry is always the original charged amount. 'amount_refunded' tracks cumulative refunds."
        ),
    ] = None


class CheckoutSessionWithOrder(CheckoutSessionBase):
    order: Order
