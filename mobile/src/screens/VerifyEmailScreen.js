import React, { useState } from 'react'
import {
    View, Text, TextInput, TouchableOpacity,
    StyleSheet, ActivityIndicator, Alert,
    KeyboardAvoidingView, Platform, ScrollView
} from 'react-native'
import { LinearGradient } from 'expo-linear-gradient'
import OccitanCross from '../components/OccitanCross'
import client, { getErrorMessage } from '../api/client'
import { useAuth } from '../context/AuthContext'

export default function VerifyEmailScreen({ navigation }) {
    const { token, user, markEmailVerified } = useAuth()
    const [code, setCode] = useState('')
    const [loading, setLoading] = useState(false)
    const [resending, setResending] = useState(false)
    const headers = { Authorization: `Bearer ${token}` }

    // Quitter l'écran : retour en arrière s'il y a un écran avant, sinon les onglets
    function leave() {
        if (navigation.canGoBack()) navigation.goBack()
        else navigation.replace('Tabs')
    }

    async function handleVerify() {
        if (code.trim().length !== 6) {
            Alert.alert('Erreur', 'Le code contient 6 chiffres.')
            return
        }
        setLoading(true)
        try {
            await client.post('/auth/verify-email/', { code: code.trim() }, { headers })
            markEmailVerified()
            Alert.alert(
                'Email vérifié !',
                'Tu peux maintenant publier, commenter et écrire.',
                [{ text: 'Continuer', onPress: leave }]
            )
        } catch (e) {
            // Déjà vérifié (par exemple sur un autre téléphone) : pour l'utilisateur, c'est un succès
            if (e.response?.data?.code === 'ALREADY_VERIFIED') {
                markEmailVerified()
                leave()
                return
            }
            Alert.alert('Erreur', getErrorMessage(e, 'Code incorrect.'))
        } finally {
            setLoading(false)
        }
    }

    async function handleResend() {
        setResending(true)
        try {
            const res = await client.post('/auth/resend-verification/', {}, { headers })
            setCode('')
            Alert.alert('Code envoyé', res.data.detail)
        } catch (e) {
            Alert.alert('Erreur', getErrorMessage(e, "Impossible d'envoyer le code."))
        } finally {
            setResending(false)
        }
    }

    return (
        <KeyboardAvoidingView
            style={{ flex: 1 }}
            behavior={Platform.OS === 'ios' ? 'padding' : 'height'}
        >
            <LinearGradient colors={['#FF2A3C', '#E4002B', '#B80020']} style={styles.screen}>
                <ScrollView contentContainerStyle={styles.scroll} keyboardShouldPersistTaps="handled">
                    <View style={styles.logoSection}>
                        <OccitanCross size={64} color="#F5C518" />
                        <Text style={styles.appName}>FOOT CONNECT</Text>
                        <Text style={styles.region}>OCCITANIE</Text>
                    </View>

                    <View style={styles.card}>
                        <Text style={styles.cardTitle}>VÉRIFIE{'\n'}TON EMAIL</Text>
                        <Text style={styles.subtitle}>
                            Un code à 6 chiffres a été envoyé à{' '}
                            <Text style={styles.email}>{user?.email}</Text>
                            . Il est valable 15 minutes.
                        </Text>

                        <Text style={styles.label}>Code reçu par email</Text>
                        <TextInput
                            style={[styles.input, styles.codeInput]}
                            placeholder="123456"
                            placeholderTextColor="#A8A29B"
                            value={code}
                            onChangeText={setCode}
                            keyboardType="number-pad"
                            maxLength={6}
                            autoFocus
                        />

                        <LinearGradient
                            colors={['#E4002B', '#FF5A1F']}
                            start={{ x: 0, y: 0 }}
                            end={{ x: 1, y: 0 }}
                            style={styles.button}
                        >
                            <TouchableOpacity
                                style={styles.buttonInner}
                                onPress={handleVerify}
                                disabled={loading}
                            >
                                {loading
                                    ? <ActivityIndicator color="#fff" />
                                    : <Text style={styles.buttonText}>Valider</Text>
                                }
                            </TouchableOpacity>
                        </LinearGradient>

                        <TouchableOpacity onPress={handleResend} disabled={resending}>
                            <Text style={styles.linkStrong}>
                                {resending ? 'Envoi en cours…' : 'Renvoyer le code'}
                            </Text>
                        </TouchableOpacity>

                        <TouchableOpacity onPress={leave} style={{ marginTop: 16 }}>
                            <Text style={styles.link}>Plus tard</Text>
                        </TouchableOpacity>
                    </View>
                </ScrollView>
            </LinearGradient>
        </KeyboardAvoidingView>
    )
}

const styles = StyleSheet.create({
    screen: { flex: 1 },
    scroll: { flexGrow: 1 },
    logoSection: { alignItems: 'center', justifyContent: 'center', paddingTop: 60, paddingBottom: 24 },
    appName: { fontFamily: 'Anton_400Regular', fontSize: 36, color: '#fff', lineHeight: 40 },
    region: { fontFamily: 'Anton_400Regular', fontSize: 15, color: '#F5C518', letterSpacing: 8, marginTop: 4 },
    card: {
        backgroundColor: '#fff', borderTopLeftRadius: 32, borderTopRightRadius: 32,
        padding: 28, paddingBottom: 40, flex: 1,
    },
    cardTitle: {
        fontFamily: 'Anton_400Regular', fontSize: 26, color: '#1A1614',
        textAlign: 'center', marginBottom: 12, lineHeight: 30,
    },
    subtitle: {
        fontFamily: 'PlusJakartaSans_400Regular', fontSize: 14, color: '#5C564F',
        textAlign: 'center', marginBottom: 24, lineHeight: 20,
    },
    email: { color: '#E4002B', fontFamily: 'PlusJakartaSans_700Bold' },
    label: { fontFamily: 'PlusJakartaSans_700Bold', fontSize: 12, color: '#1A1614', marginBottom: 6 },
    input: {
        height: 50, backgroundColor: '#F4F1EC', borderRadius: 14, paddingHorizontal: 16,
        fontSize: 15, fontFamily: 'PlusJakartaSans_400Regular', color: '#1A1614', marginBottom: 16,
    },
    codeInput: { fontSize: 24, fontFamily: 'Anton_400Regular', letterSpacing: 6, textAlign: 'center' },
    button: {
        borderRadius: 15, marginTop: 8, marginBottom: 20,
        shadowColor: '#E4002B', shadowOffset: { width: 0, height: 8 },
        shadowOpacity: 0.4, shadowRadius: 16, elevation: 6,
    },
    buttonInner: { height: 54, alignItems: 'center', justifyContent: 'center' },
    buttonText: { fontFamily: 'PlusJakartaSans_800ExtraBold', fontSize: 15, color: '#fff' },
    linkStrong: {
        fontFamily: 'PlusJakartaSans_700Bold', textAlign: 'center', color: '#E4002B', fontSize: 14,
    },
    link: {
        fontFamily: 'PlusJakartaSans_400Regular', textAlign: 'center', color: '#5C564F', fontSize: 14,
    },
})