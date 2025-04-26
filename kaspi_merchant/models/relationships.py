from pydantic import BaseModel

class LinksObject(BaseModel):
    self: str
    related: str

class DataObject(BaseModel):
    id: str
    type: str

class EntriesRelationship(BaseModel):
    links: LinksObject

class Relationship(BaseModel):
    links: LinksObject
    data: DataObject
