from rest_framework import viewsets
from rest_framework.permissions import IsAuthenticated
from config.permissions import require_admin
from .models import Club
from .serializers import ClubSerializer


class ClubViewSet(viewsets.ModelViewSet):
    queryset = Club.objects.all().order_by('name')
    serializer_class = ClubSerializer
    permission_classes = [IsAuthenticated]
    
    def create(self, request, *args, **kwargs):
        require_admin(request.user)
        return super().create(request, *args, **kwargs)
    
    def update(self, request, *args, **kwargs):
        require_admin(request.user)
        return super().update(request, *args, **kwargs)
    
    def destroy(self, request, *args, **kwargs):
        require_admin(request.user)
        return super().destroy(request, *args, **kwargs)