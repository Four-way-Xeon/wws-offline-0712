"""Per-mount reticles for the 1219756 local game. All lengths are map units."""
import math


def ellipse(profile, distance, maximum, factor=1.):
    """Use the same near taper and two interpolated ratios as the client HUD."""
    actual = max(0.,min(distance,maximum))
    ref = max(actual,profile['taperDist'])
    if not actual or not factor or not ref:
        return 0.,0.
    minimum = profile['minRadius']
    radius = minimum+(profile['idealRadius']-minimum)*ref/profile['idealDistance']
    horizontal = radius*factor*(actual/ref)
    along = min(1.,ref/maximum)
    split = profile['delim']
    middle = profile['radiusOnDelim']
    if along<split:
        first = profile['radiusOnZero']
        ratio = first+(middle-first)*along/split
    else:
        ratio = middle+(profile['radiusOnMax']-middle)*(along-split)/(1.-split)
    return horizontal,horizontal*ratio


def point(rng, radii, profile, sigma_factor=1.):
    """One independent draw within the HUD ellipse.

    Local approximation of the distribution inside the outline. The packed
    client has the profile, not the online server's sequence of random draws.
    Inverse sampling avoids retry loops for the lowest secondary sigma.
    """
    horizontal,vertical = radii
    if not horizontal:
        return 0.,0.
    u = rng.random()
    if profile['normal']:
        sigma = profile['sigma']*sigma_factor
        u = -2.*math.log1p(u*math.expm1(-.5*sigma*sigma))/(sigma*sigma)
    radius = math.sqrt(u)
    angle = rng.random()*(2.*math.pi)
    return horizontal*radius*math.cos(angle),vertical*radius*math.sin(angle)


def display_width(guns, index=0):
    """Port size in displayed ship metres, as in calcDispersion."""
    width,_ = ellipse(guns['dispersion'][index],guns['distance'],guns['distance'],
                      guns.get('radiusFactor',1.))
    return 30.*width

