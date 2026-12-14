from rest_framework import status
from rest_framework.views import APIView
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from django.shortcuts import get_object_or_404
from config.exceptions import ApiError
from config.permissions import require_verified_email
from users.models import User
from .models import Conversation, Message
from .serializers import ConversationSerializer, MessageSerializer


def require_participant(conversation, user):
    """Lève une erreur 403 si l'utilisateur ne fait pas partie de la conversation."""
    if user not in [conversation.user1, conversation.user2]:
        raise ApiError('FORBIDDEN', "Vous ne participez pas à cette conversation.", 403)


class ConversationListView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        conversations = Conversation.objects.filter(
            user1=request.user
        ) | Conversation.objects.filter(
            user2=request.user
        )
        serializer = ConversationSerializer(conversations, many=True, context={'request': request})
        return Response(serializer.data)
    
    def post(self, request):
        target_id = request.data.get('target_user_id')
        target = get_object_or_404(User, id=target_id)

        if target == request.user:
            raise ApiError('SELF_ACTION', 'Impossible de créer une conversation avec soi-même.')
        
        conversation = Conversation.objects.filter(
            user1=request.user, user2=target
        ).first() or Conversation.objects.filter(
            user1=target, user2=request.user
        ).first()

        if not conversation:
            conversation = Conversation.objects.create(user1=request.user, user2=target)

        serializer = ConversationSerializer(conversation, context={'request': request})
        return Response(serializer.data, status=status.HTTP_201_CREATED)
    

class MessageListView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request, conversation_id):
        conversation = get_object_or_404(Conversation, id=conversation_id)

        require_participant(conversation, request.user)
        
        messages = conversation.messages.all()
        return Response(MessageSerializer(messages, many=True).data)
    
    def post(self, request, conversation_id):
        require_verified_email(request.user)
        conversation = get_object_or_404(Conversation, id=conversation_id)

        require_participant(conversation, request.user)
        
        serializer = MessageSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        serializer.save(sender=request.user, conversation=conversation)
        conversation.save()
        return Response(serializer.data, status=status.HTTP_201_CREATED)
    

class MarkReadView(APIView):
    permission_classes = [IsAuthenticated]

    def patch(self, request, conversation_id):
        conversation = get_object_or_404(Conversation, id=conversation_id)
        
        require_participant(conversation, request.user)

        updated = conversation.messages.filter(
            is_read=False
        ).exclude(sender=request.user).update(is_read=True)
        return Response({'marked_read': updated})
