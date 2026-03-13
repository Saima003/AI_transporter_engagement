from typing import List, Literal, Optional
from pydantic import BaseModel, Field


class POC(BaseModel):
    name: str
    phone: str
    whatsapp: Optional[str] = None
    email: Optional[str] = None
    priority: int = 1


class Interaction(BaseModel):
    channel: Literal["call", "whatsapp"]
    eventType: str
    callSid: Optional[str] = None
    messageSid: Optional[str] = None
    from_: Optional[str] = Field(default=None, alias="from")
    to: Optional[str] = None
    digits: Optional[str] = None
    body: Optional[str] = None
    meta: Optional[dict] = None
    createdAt: Optional[str] = None

    class Config:
        populate_by_name = True


class TransporterCreate(BaseModel):
    transporterCode: Optional[str] = None
    transporterName: str
    rfqLaunchMedium: Optional[str] = None
    incumbent: bool = False
    shortlisted: bool = False
    emdAmountLakhs: Optional[float] = None
    emdAvailable: bool = False
    emdWaiverAvailable: bool = False
    ratecardSubmitted: bool = False
    interested: Literal["yes", "no", "unknown"] = "unknown"
    notInterestedReasonCode: Optional[str] = None
    notInterestedReasonText: Optional[str] = None
    language: Optional[Literal["hi", "en"]] = None
    activePocIndex: int = 0
    pocs: List[POC] = []
    callAttemptsOnCurrentPoc: int = 0
    totalCallAttempts: int = 0
    lastAnsweredPocPhone: Optional[str] = None
    lastCallAt: Optional[str] = None
    nextCallDueAt: Optional[str] = None
    extensionRequested: bool = False
    extensionRequestedTill: Optional[str] = None
    emdRolloverRequested: bool = False
    rfqDocumentsSubmitted: bool = False
    thankYouSent: bool = False
    workflowStage: str = "initial_contact"
    interactions: List[dict] = []
