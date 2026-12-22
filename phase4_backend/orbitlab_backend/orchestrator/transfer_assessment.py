"""Assess recorded post-burn states against requested transfer references.

The thresholds are reference tolerances, not user-specified mission accuracy.
A missing or malformed state is explicitly unverified rather than nominal.
"""
import math

RADIUS_REL_TOLERANCE=0.001
RADIUS_MIN_TOLERANCE_KM=1.0
ECCENTRICITY_TOLERANCE=0.001

def assess_transfers(experiment, state_report, burn_epochs, body_radius_km):
    maneuvers=experiment.get("maneuvers") or []
    targets=[m for m in maneuvers if m.get("type")=="TargetedHohmannTransfer"]
    if not targets:return []
    try:
        rows=[[float(x) for x in line.split()] for line in (state_report or "").splitlines() if line.strip()]
        if len(rows)!=len(targets) or any(len(row)!=4 or not all(math.isfinite(x) for x in row) for row in rows): raise ValueError()
        if not math.isfinite(body_radius_km) or body_radius_km<=0:raise ValueError()
        indices=[];offset=0
        for man in maneuvers:
            if man.get("type")=="TargetedHohmannTransfer":indices.append(offset+1);offset+=2
            else:offset+=1
        if len(burn_epochs)!=offset or any(abs(row[0]-burn_epochs[idx])>.01 for row,idx in zip(rows,indices)):raise ValueError()
    except (ValueError,TypeError,IndexError,AttributeError):
        return [{"maneuverId":m.get("id"),"status":"unverified","message":"Transfer target could not be verified from GMAT's post-burn state report."} for m in targets]
    out=[]
    for man,(epoch,altitude,sma,ecc) in zip(targets,rows):
        objective=man.get("targetObjectives") or {};target=objective.get("targetOrbitRadiusKm");target_e=objective.get("targetEccentricity")
        if target_e is None: target_e=0.0
        if not isinstance(target,(int,float)) or isinstance(target,bool) or not math.isfinite(target) or target<=0 or not isinstance(target_e,(int,float)) or isinstance(target_e,bool) or not math.isfinite(target_e) or ecc<0:
            out.append({"maneuverId":man.get("id"),"status":"unverified","message":"Transfer target or post-burn state is invalid."});continue
        radius=altitude+body_radius_km;tol=max(RADIUS_MIN_TOLERANCE_KM,target*RADIUS_REL_TOLERANCE)
        outside=abs(radius-target)>tol or abs(ecc-target_e)>ECCENTRICITY_TOLERANCE
        status="outside_reference_tolerance" if outside else "within_reference_tolerance"
        msg=("Transfer target not met within reference tolerances: post-burn osculating radius %.3f km vs %.3f km requested (reference tolerance %.3f km); eccentricity %.6f vs %.6f requested (reference tolerance %.6f). Analytic two-body burns are approximate under perturbations." % (radius,target,tol,ecc,target_e,ECCENTRICITY_TOLERANCE)) if outside else ("Post-burn transfer state is within the stated reference tolerances.")
        out.append({"maneuverId":man.get("id"),"status":status,"burnEpochSeconds":epoch,"requestedRadiusKm":target,"actualRadiusKm":radius,"radiusErrorKm":radius-target,"radiusToleranceKm":tol,"requestedEccentricity":target_e,"actualEccentricity":ecc,"eccentricityTolerance":ECCENTRICITY_TOLERANCE,"actualSemiMajorAxisKm":sma,"message":msg})
    return out
