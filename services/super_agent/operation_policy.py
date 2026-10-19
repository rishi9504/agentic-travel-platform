"""Trusted concrete local schemas and read-only operation policy."""
import re
from pydantic import BaseModel,ConfigDict,Field,ValidationError
from services.studio_api.errors import DomainError
from .contracts import Observation

class Arguments(BaseModel):
    model_config=ConfigDict(extra='forbid')
    route:str=Field(min_length=1,max_length=1000)
    interests:str|None=Field(default=None,max_length=1000)
    max_detour_minutes:float|None=Field(default=None,ge=0,le=1440)
    destination:str|None=Field(default=None,max_length=1000)
    prior:str|None=Field(default=None,max_length=2000)

class Contracts:
    inputs={'discovery_request:v3':Arguments,'input:v1':Arguments}
    outputs={'discovery_response:v2':Observation,'output:v1':Observation}
    adapters={'fake':{'maps.search_along_route:v3','ticket.create:v1'}}
    def known(self,manifest):
        if manifest['input_schema_ref'] not in self.inputs or manifest['output_schema_ref'] not in self.outputs:
            raise DomainError('RUNTIME_UNKNOWN_SCHEMA')
        # The checkpoint's provider-neutral declaration denotes this fixture adapter only.
        if manifest['model']['provider'] not in {'fake','provider-neutral'}:raise DomainError('RUNTIME_UNKNOWN_ADAPTER')
        if any(dep not in self.adapters['fake'] for dep in manifest['tool_dependencies']):raise DomainError('RUNTIME_UNKNOWN_ADAPTER')
    def arguments(self,reference,entities):
        try:return self.inputs[reference].model_validate(entities).model_dump(exclude_none=True)
        except (KeyError,ValidationError):raise DomainError('RUNTIME_INVALID_ARGUMENTS') from None
    def output(self,reference,value,entities):
        try:result=self.outputs[reference].model_validate(value)
        except (KeyError,ValidationError):raise DomainError('RUNTIME_INVALID_OUTPUT') from None
        if re.search(r'(?i)(bearer|credential|password|secret|ref:|https?://)',result.summary):
            result=result.model_copy(update={'summary':'[redacted provider text]'})
        limit=entities.get('max_detour_minutes')
        if limit is not None and (result.detour_minutes is None or result.detour_minutes>float(limit)):
            result=result.model_copy(update={'satisfied':False})
        return result
