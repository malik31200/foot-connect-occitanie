import React from 'react'
import { NavigationContainer } from '@react-navigation/native'
import { createBottomTabNavigator } from '@react-navigation/bottom-tabs'
import { TouchableOpacity, StyleSheet, View, ActivityIndicator } from 'react-native'
import { Ionicons } from '@expo/vector-icons'
import { AuthProvider, useAuth } from './src/context/AuthContext'
import { useSafeAreaInsets } from 'react-native-safe-area-context'
import FeedScreen from './src/screens/FeedScreen'
import MatchesScreen from './src/screens/MatchesScreen'
import PublishScreen from './src/screens/PublishScreen'
import MessagesScreen from './src/screens/MessagesScreen'
import ProfileScreen from './src/screens/ProfileScreen'
import LoginScreen from './src/screens/LoginScreen'
import RegisterScreen from './src/screens/RegisterScreen'
import ConversationScreen from './src/screens/ConversationScreen'
import EditProfileScreen from './src/screens/EditProfileScreen'
import PostDetailScreen from './src/screens/PostDetailScreen'
import ForgotPasswordScreen from './src/screens/ForgotPasswordScreen'
import FollowListScreen from './src/screens/FollowListScreen'
import SearchScreen from './src/screens/SearchScreen'
import VerifyEmailScreen from './src/screens/VerifyEmailScreen'
import ChangePasswordScreen from './src/screens/ChangePasswordScreen'
import { createNativeStackNavigator } from '@react-navigation/native-stack'

import { useFonts } from 'expo-font'
import { Anton_400Regular } from '@expo-google-fonts/anton'
import {
  PlusJakartaSans_400Regular,
  PlusJakartaSans_600SemiBold,
  PlusJakartaSans_700Bold,
  PlusJakartaSans_800ExtraBold,
} from '@expo-google-fonts/plus-jakarta-sans'

const Tab = createBottomTabNavigator()
const Stack = createNativeStackNavigator()

function FABButton({ onPress }) {
  return (
    <TouchableOpacity style={styles.fab} onPress={onPress}>
      <Ionicons name="add" size={32} color="#1A1614" />
    </TouchableOpacity>
  )
}

function TabNavigator() {
  const insets = useSafeAreaInsets()
  return (
    <Tab.Navigator
      screenOptions={{
        headerShown: false,
        tabBarActiveTintColor: '#E4002B',
        tabBarInactiveTintColor: '#A8A29B',
        tabBarStyle: {
          position: 'absolute',
          height: 60 + insets.bottom,
          paddingBottom: insets.bottom,
          backgroundColor: 'rgba(255,255,255,0.92)',
          borderTopWidth: 0.5,
          borderTopColor: '#EDE9E4',
          elevation: 0,
        },
      }}
    >
      <Tab.Screen
        name="Accueil"
        component={FeedScreen}
        options={{
          tabBarIcon: ({ color, size }) => (
            <Ionicons name="home" size={size} color={color} />
          ),
          tabBarStyle: {
            position: 'absolute',
            height: 60 + insets.bottom,
            paddingBottom: insets.bottom,
            backgroundColor: 'rgba(14,11,10,0.72)',
            borderTopWidth: 0,
            elevation: 0,
          },
          tabBarActiveTintColor: '#fff',
          tabBarInactiveTintColor: 'rgba(255,255,255,0.6)',
        }}
      />
      <Tab.Screen
        name="Matchs"
        component={MatchesScreen}
        options={{
          tabBarIcon: ({ color, size }) => (
            <Ionicons name="football" size={size} color={color} />
          ),
        }}
      />
      <Tab.Screen
        name="Publier"
        component={PublishScreen}
        options={{
          tabBarButton: (props) => <FABButton {...props} />
        }}
      />
      <Tab.Screen
        name="Messages"
        component={MessagesScreen}
        options={{
          tabBarIcon: ({ color, size }) => (
            <Ionicons name="chatbubble" size={size} color={color} />
          ),
        }}
      />
      <Tab.Screen
        name="Profil"
        component={ProfileScreen}
        options={{
          tabBarIcon: ({ color, size }) => (
            <Ionicons name="person" size={size} color={color} />
          ),
        }}
      />
    </Tab.Navigator>
  )
}

function MainNavigator() {
  const { user } = useAuth()
  // Compte non vérifié (juste après l'inscription, ou à l'ouverture de l'appli) : l'écran de vérification s'affiche en premier
  const firstScreen = user?.email_verified === false ? 'VerifyEmail' : 'Tabs'
  return (
    <Stack.Navigator initialRouteName={firstScreen} screenOptions={{ headerShown: true }}>
      <Stack.Screen
        name="Tabs"
        component={TabNavigator}
        options={{ headerShown: false }}
      />
      <Stack.Screen
        name="Conversation"
        component={ConversationScreen}
        options={({ route }) => ({
          title: route.params.username,
          headerStyle: { backgroundColor: '#E4002B' },
          headerTintColor: '#fff',
          headerTitleStyle: { fontFamily: 'Anton_400Regular', fontSize: 20 },
          headerBackTitleVisible: false,
        })}
      />
      <Stack.Screen
        name="Profile"
        component={ProfileScreen}
        options={({ route }) => ({ title: route.params?.username || 'Profil' })}
      />
      <Stack.Screen
        name="PostDetail"
        component={PostDetailScreen}
        options={{ headerShown: false }}
      />
      <Stack.Screen
        name="EditProfile"
        component={EditProfileScreen}
        options={{
          title: 'Modifier le profil',
          headerStyle: { backgroundColor: '#E4002B' },
          headerTintColor: '#fff',
          headerTitleStyle: { fontFamily: 'Anton_400Regular', fontSize: 20 },
          headerBackTitleVisible: false,
        }}
      />
      <Stack.Screen
        name="FollowList"
        component={FollowListScreen}
        options={{ headerShown: false }}
      />
      <Stack.Screen
        name="Search"
        component={SearchScreen}
        options={{ headerShown: false }}
      />
      <Stack.Screen
        name="VerifyEmail"
        component={VerifyEmailScreen}
        options={{ headerShown: false }}
      />
      <Stack.Screen
        name="ChangePassword"
        component={ChangePasswordScreen}
        options={{
          title: 'Mot de passe',
          headerStyle: { backgroundColor: '#E4002B' },
          headerTintColor: '#fff',
          headerTitleStyle: { fontFamily: 'Anton_400Regular', fontSize: 20 },
          headerBackTitleVisible: false,
        }}
      />
      <Stack.Screen
        name="ForgotPassword"
        component={ForgotPasswordScreen}
        options={{ headerShown: false }}
      />
    </Stack.Navigator>
  )
}

function AuthNavigator() {
  return (
    <Stack.Navigator screenOptions={{ headerShown: false }}>
      <Stack.Screen name="Login" component={LoginScreen} />
      <Stack.Screen name="Register" component={RegisterScreen} />
      <Stack.Screen name="ForgotPassword" component={ForgotPasswordScreen} />
    </Stack.Navigator>
  )
}

function RootNavigator() {
  const { token, loading } = useAuth()
  // Pendant la vérification du token stocké : écran de chargement neutre
  if (loading) {
    return (
      <View style={{ flex: 1, justifyContent: 'center', alignItems: 'center', backgroundColor: '#E4002B' }}>
        <ActivityIndicator color="#fff" size="large" />
      </View>
    )
  }
  return token ? <MainNavigator /> : <AuthNavigator />
}

export default function App() {
  const [fontsLoaded] = useFonts({
    Anton_400Regular,
    PlusJakartaSans_400Regular,
    PlusJakartaSans_600SemiBold,
    PlusJakartaSans_700Bold,
    PlusJakartaSans_800ExtraBold,
  })

  if (!fontsLoaded) {
    return <View style={{ flex: 1, justifyContent: 'center', alignItems: 'center'}}>
      <ActivityIndicator color="#E4002B" />
    </View>
  }
  return (
    <AuthProvider>
      <NavigationContainer>
        <RootNavigator />
      </NavigationContainer>
    </AuthProvider>
  )
}

const styles = StyleSheet.create({
  fab: {
    width: 56,
    height: 56,
    borderRadius: 28,
    backgroundColor: '#F5C518',
    justifyContent: 'center',
    alignItems: 'center',
    marginBottom: 16,
    shadowColor: '#000',
    shadowOffset: { width: 0, height: 2 },
    shadowOpacity: 0.25,
    shadowRadius: 4,
    elevation: 5,
  },
})
