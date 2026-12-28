from pydantic import BaseModel, EmailStr, Field, HttpUrl

class RegisterIn(BaseModel):
    email: EmailStr
    password: str = Field(min_length=12, max_length=128)
    organization_name: str = Field(min_length=2, max_length=120)

class LoginIn(BaseModel):
    email: EmailStr
    password: str

class TokenOut(BaseModel):
    access_token: str
    token_type: str = "bearer"

class NodeIn(BaseModel):
    name: str = Field(min_length=2, max_length=120)
    rpc_url: HttpUrl
    rpc_username: str = Field(min_length=1, max_length=120)
    rpc_password: str = Field(min_length=1, max_length=256)

class PlanCheckoutIn(BaseModel):
    plan_id: str = Field(pattern=r"^(starter|pro|business)$")

class SubscriptionPaymentVerificationIn(BaseModel):
    razorpay_payment_id: str = Field(min_length=8, max_length=128)
    razorpay_subscription_id: str = Field(min_length=8, max_length=128)
    razorpay_signature: str = Field(min_length=32, max_length=256)
