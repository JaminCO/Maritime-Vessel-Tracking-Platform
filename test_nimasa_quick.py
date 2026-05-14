#!/usr/bin/env python3
"""
Quick test script for NIMASA collision avoidance integration.
Run: python test_nimasa_quick.py
"""

import json
from app.services.collision_service import CollisionAvoidanceService, calculate_cri

def test_cri_calculation():
    """Test CRI calculation with sample vessels."""
    print("=" * 70)
    print("NIMASA COLLISION AVOIDANCE — QUICK TEST")
    print("=" * 70)
    
    own_vessel = {
        "mmsi": "219000000",
        "lat": 6.4000,
        "lon": 3.5000,
        "heading": 90,
        "speed": 12.5,
        "length": 150.0
    }
    
    threat_vessel = {
        "mmsi": "219000001",
        "lat": 6.4050,
        "lon": 3.5050,
        "heading": 270,
        "speed": 10.0,
        "length": 120.0
    }
    
    print("\n📍 OWN VESSEL:")
    print(f"   MMSI: {own_vessel['mmsi']}")
    print(f"   Position: {own_vessel['lat']:.4f}°N, {own_vessel['lon']:.4f}°E")
    print(f"   Course/Speed: {own_vessel['heading']}°, {own_vessel['speed']} kn")
    
    print("\n📍 NEARBY VESSEL:")
    print(f"   MMSI: {threat_vessel['mmsi']}")
    print(f"   Position: {threat_vessel['lat']:.4f}°N, {threat_vessel['lon']:.4f}°E")
    print(f"   Course/Speed: {threat_vessel['heading']}°, {threat_vessel['speed']} kn")
    
    # Calculate CRI
    cri_result = calculate_cri(own_vessel, threat_vessel)
    
    print("\n📊 COLLISION RISK INDEX (CRI):")
    print(f"   CRI: {cri_result['cri']:.4f}")
    print(f"   Distance: {cri_result['distance']:.4f} nm")
    print(f"   Bearing: {cri_result['bearing']:.2f}°")
    print(f"   TCPA: {cri_result['tcpa']:.2f} min")
    print(f"   DCPA: {cri_result['dcpa']:.4f} nm")
    
    # Threat assessment
    if cri_result['cri'] >= 0.7:
        threat_level = "🚨 CRITICAL"
    elif cri_result['cri'] >= 0.5:
        threat_level = "⚠️  WARNING"
    elif cri_result['cri'] >= 0.33:
        threat_level = "ℹ️  CAUTION"
    else:
        threat_level = "✅ SAFE"
    
    print(f"\n   Status: {threat_level}")
    
    # Service test (will warn about model not loading)
    print("\n" + "=" * 70)
    print("COLLISION AVOIDANCE SERVICE TEST")
    print("=" * 70)
    
    try:
        service = CollisionAvoidanceService()
        result = service.process_ais_update(own_vessel, [threat_vessel])
        
        print(f"\n✅ Service initialized")
        print(f"   Threat Detected: {result['threat_detected']}")
        print(f"   Threats Count: {result['threats_count']}")
        
        if result.get('alert'):
            print(f"   Alert: {result['alert']}")
        
        if result.get('recommendation_direction'):
            print(f"   Recommendation: {result['recommendation_direction']} {result.get('recommendation_degrees', 0):.1f}°")
    
    except Exception as e:
        print(f"\n❌ Service error: {e}")
    
    print("\n" + "=" * 70)
    print("✅ Quick test complete!")
    print("=" * 70)
    print("\nNEXT STEPS:")
    print("1. Place trained model: maritime_collision_avoidance_ppo.zip")
    print("2. Run: pip install -r requirements.txt")
    print("3. Run tests: pytest tests/test_collision_avoidance.py -v")
    print("4. Start API: uvicorn app.main:app --reload")
    print("5. Visit: http://localhost:8000/docs")


if __name__ == "__main__":
    test_cri_calculation()
