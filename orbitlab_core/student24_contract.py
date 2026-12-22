"""Civilian classroom task IR. Complement, do not overload, the existing Experiment AST."""
from __future__ import annotations
from typing import Annotated, Literal, Union
from pydantic import BaseModel, ConfigDict, Field, TypeAdapter, model_validator
from math import sqrt, isfinite
class Strict(BaseModel):
    model_config=ConfigDict(extra="forbid", allow_inf_nan=False)
Number=Annotated[float,Field(allow_inf_nan=False)]
Identifier=Annotated[str,Field(pattern=r"^[A-Za-z][A-Za-z0-9 _-]{0,47}$")]
Vec=tuple[Number,Number,Number]
Alt=Annotated[float,Field(ge=220,le=50000)]
class Orbit(Strict):
    altitudeKm: Alt
    inclinationDeg: float=Field(ge=0,le=180)
    phaseDeg: float=Field(ge=0,lt=360)
    raanDeg: float=Field(default=0,ge=0,lt=360)
class Timing(Strict):
    durationS: float=Field(ge=60,le=43200)
    sampleS: float=Field(ge=10,le=900)
    @model_validator(mode="after")
    def cadence(self):
        if self.sampleS>self.durationS or self.durationS/self.sampleS>4320: raise ValueError("invalid sample cadence")
        return self
class GroundTrack(Timing):
    op: Literal["ground_track"]
    orbit: Orbit
    greenwichAtStartDeg: float=Field(ge=0,lt=360)
class Compare(Timing):
    op: Literal["compare_gravity"]
    orbit: Orbit
    models: tuple[Literal["point_mass"], Literal["J2"]]
class Sweep(Strict):
    op: Literal["sweep_altitude"]
    altitudesKm: list[Alt]=Field(min_length=2,max_length=10)
    @model_validator(mode="after")
    def distinct(self):
        if len(set(self.altitudesKm))!=len(self.altitudesKm): raise ValueError("duplicate altitudes")
        return self
class Phase(Strict):
    op: Literal["phase_rendezvous"]
    altitudeKm: Alt
    targetAheadDeg: float=Field(gt=0,le=45)
    phasingLaps: int=Field(ge=2,le=8)
class Finite(Timing):
    op: Literal["finite_thrust"]
    orbit: Orbit
    startS: float=Field(ge=0,le=43200)
    burnS: float=Field(gt=0,le=1800)
    thrustN: float=Field(gt=0,le=100)
    dryMassKg: float=Field(ge=10,le=10000)
    fuelKg: float=Field(gt=0,le=1000)
    ispS: float=Field(ge=50,le=1000)
    direction: Literal["prograde","retrograde"]
    @model_validator(mode="after")
    def possible(self):
        if self.startS+self.burnS>self.durationS: raise ValueError("burn extends after stop")
        if self.burnS*self.thrustN/(9.80665*self.ispS)>=self.fuelKg: raise ValueError("insufficient propellant")
        return self
class Lambert(Strict):
    op: Literal["lambert"]
    r1Km: Vec
    r2Km: Vec
    timeOfFlightS: float=Field(ge=300,le=20000)
    branch: Literal["prograde","retrograde"]
    revolutions: Literal[0]
    @model_validator(mode="after")
    def valid_positions(self):
        for r in (self.r1Km,self.r2Km):
            if not 6500<=sqrt(sum(x*x for x in r))<=80000: raise ValueError("outside educational Earth domain")
        return self
class Lesson(Strict):
    op: Literal["guided_mission"]
    destination: Literal["Moon","Mars"]
    startingAltitudeKm: Alt
    show: Literal["flight_time","departure_speed","phases"]
class Formation(Timing):
    op: Literal["multiple_satellites"]
    satellites: dict[Identifier,Orbit]=Field(min_length=2,max_length=8)
class Fit(Strict):
    op: Literal["fit_positions"]
    observationSet: Identifier
    frame: Literal["EarthMJ2000Eq"]
    measurement: Literal["position_km"]
class TLE(Strict):
    op: Literal["import_tle"]
    elementSet: Identifier
    durationS: int=Field(ge=60,le=86400)
    sampleS: int=Field(ge=10,le=900)
    @model_validator(mode="after")
    def cadence(self):
        if self.sampleS>self.durationS or self.durationS/self.sampleS>4320: raise ValueError("invalid sample cadence")
        return self
class Saved(Strict):
    op: Literal["reopen_mission"]
    savedName: Identifier
StudentTask=Annotated[Union[GroundTrack,Compare,Sweep,Phase,Finite,Lambert,Lesson,Formation,Fit,TLE,Saved],Field(discriminator="op")]
class StudentRequest(Strict):
    version: Literal["student-1"]
    task: StudentTask
class Observation(Strict):
    tS: float=Field(ge=0,le=1800)
    positionKm: Vec
class FitData(Strict):
    frame: Literal["EarthMJ2000Eq"]
    timeBasis: Literal["elapsed_SI_seconds"]
    samples: list[Observation]=Field(min_length=4,max_length=16)
    @model_validator(mode="after")
    def check(self):
        t=[a.tS for a in self.samples]
        if t[0]!=0 or any(b<=a for a,b in zip(t,t[1:])) or t[-1]<60: raise ValueError("start at t=0 and strictly increase for at least 60 s")
        if any(not 6500<=sqrt(sum(v*v for v in o.positionKm))<=60000 for o in self.samples): raise ValueError("position outside classroom Earth range")
        return self

