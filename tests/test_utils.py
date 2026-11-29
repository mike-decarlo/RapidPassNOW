from utils import haversine
import pytest

def test_haversine_distance():
    # Test distance between two known points (e.g., New York and London)
    # NY: 40.7128, -74.0060
    # London: 51.5074, -0.1278
    # Approximate distance is ~5570 km
    lat1, lon1 = 40.7128, -74.0060
    lat2, lon2 = 51.5074, -0.1278
    
    distance = haversine(lat1, lon1, lat2, lon2)
    assert distance == pytest.approx(5570, abs=50) # Allow for some approximation

def test_haversine_same_point():
    # Distance between the same point should be 0
    lat, lon = 40.7128, -74.0060
    distance = haversine(lat, lon, lat, lon)
    assert distance == 0

def test_haversine_nearby_points():
    # Test very close points
    lat1, lon1 = 40.7128, -74.0060
    lat2, lon2 = 40.7129, -74.0061
    distance = haversine(lat1, lon1, lat2, lon2)
    assert distance > 0
    assert distance < 1 # Should be less than 1 km
