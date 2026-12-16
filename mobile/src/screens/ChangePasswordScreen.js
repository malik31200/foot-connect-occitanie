import React, { useState } from 'react'
import {
    View, Text, TextInput, TouchableOpacity, StyleSheet,
    ScrollView, ActivityIndicator, Alert, KeyboardAvoidingView, Platform
} from 'react-native'
import { Ionicons } from '@expo/vector-icons'
import { LinearGradient } from 'expo-linear-gradient'
import { useAuth } from '../context/AuthContext'
import client, { getErrorMessage } from '../api/client'

// Carte #27 : changer son mot de passe depuis le profil (ancien + nouveau)
export default function ChangePasswordScreen({ navigation }) {
    const { token, login } = useAuth()
    const [oldPassword, setOldPassword] = useState('')
    const [newPassword, setNewPassword] = useState('')
    const [showPasswords, setShowPasswords] = useState(false)
    const [saving, setSaving] = useState(false)

    async function handleSave() {
        if (!oldPassword || !newPassword) {
            Alert.alert('Erreur', 'Remplis les deux champs.')
            return
        }
        setSaving(true)
        try {
            const res = await client.post('/auth/change-password/', {
                old_password: oldPassword,
                new_password: newPassword,
            }, { headers: { Authorization: `Bearer ${token}` } })
            // Les anciennes cartes sont sur liste noire : on enregistre les nouvelles, sinon ce téléphone serait déconnecté
            await login(res.data.access, res.data.refresh)
            Alert.alert('Mot de passe modifié', 'Tes autres appareils vont être déconnectés.',
                [{ text: 'OK', onPress: () => navigation.goBack() }])
        } catch (e) {
            Alert.alert('Erreur', getErrorMessage(e, 'Le mot de passe n\'a pas pu être modifié.'))
        } finally {
            setSaving(false)
        }
    }

    function passwordField(label, value, onChange, placeholder) {
        return (
            <>
                <Text style={styles.label}>{label}</Text>
                <View style={styles.inputWrapper}>
                    <TextInput
                        style={styles.inputFlex}
                        placeholder={placeholder}
                        placeholderTextColor="#A8A29B"
                        value={value}
                        onChangeText={onChange}
                        secureTextEntry={!showPasswords}
                        autoCapitalize="none"
                    />
                    <TouchableOpacity onPress={() => setShowPasswords(v => !v)} style={styles.eyeBtn}>
                        <Ionicons name={showPasswords ? 'eye-off-outline' : 'eye-outline'} size={20} color="#A8A29B" />
                    </TouchableOpacity>
                </View>
            </>
        )
    }

    return (
        <KeyboardAvoidingView style={{ flex: 1 }} behavior={Platform.OS === 'ios' ? 'padding' : 'height'}>
            <ScrollView style={styles.screen} contentContainerStyle={styles.content} keyboardShouldPersistTaps="handled">
                {passwordField('Mot de passe actuel', oldPassword, setOldPassword, 'Ton mot de passe actuel')}
                {passwordField('Nouveau mot de passe', newPassword, setNewPassword, '12 caractères min., 3 types')}

                <LinearGradient colors={['#E4002B', '#FF5A1F']} start={{ x: 0, y: 0 }} end={{ x: 1, y: 0 }} style={styles.button}>
                    <TouchableOpacity style={styles.buttonInner} onPress={handleSave} disabled={saving}>
                        {saving
                            ? <ActivityIndicator color="#fff" />
                            : <Text style={styles.buttonText}>Enregistrer</Text>}
                    </TouchableOpacity>
                </LinearGradient>

                <TouchableOpacity onPress={() => navigation.navigate('ForgotPassword')}>
                    <Text style={styles.link}>Mot de passe oublié ?</Text>
                </TouchableOpacity>
            </ScrollView>
        </KeyboardAvoidingView>
    )
}

const styles = StyleSheet.create({
    screen: { flex: 1, backgroundColor: '#F6F3EE' },
    content: { padding: 24 },
    label: { fontFamily: 'PlusJakartaSans_700Bold', fontSize: 12, color: '#1A1614', marginBottom: 6 },
    inputWrapper: {
        flexDirection: 'row', alignItems: 'center', backgroundColor: '#fff',
        borderRadius: 14, marginBottom: 16, height: 50,
    },
    inputFlex: {
        flex: 1, paddingHorizontal: 16, fontSize: 15,
        fontFamily: 'PlusJakartaSans_400Regular', color: '#1A1614',
    },
    eyeBtn: { paddingHorizontal: 14, justifyContent: 'center', alignItems: 'center' },
    button: { borderRadius: 15, marginTop: 8, marginBottom: 20 },
    buttonInner: { height: 54, alignItems: 'center', justifyContent: 'center' },
    buttonText: { fontFamily: 'PlusJakartaSans_800ExtraBold', fontSize: 15, color: '#fff' },
    link: {
        fontFamily: 'PlusJakartaSans_700Bold', textAlign: 'center',
        color: '#E4002B', fontSize: 14,
    },
})
